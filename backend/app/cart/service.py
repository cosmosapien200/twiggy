from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cart.models import Cart, CartItem
from app.cart.schemas import (
    MAX_QUANTITY,
    AddItemInput,
    CartItemOutput,
    CartOutput,
    CartRestaurant,
    ChangeQuantityInput,
)
from app.catalog.models import Restaurant
from app.catalog.service import get_dishes, unsafe_reason
from app.core import clock
from app.core.errors import ConflictError, NotFoundError, UnsafeDishError
from app.core.money import rupees
from app.pricing.service import Delivery, Line, load_fee_tiers, plan_delivery
from app.profile.service import Customer, get_customer


@dataclass(frozen=True)
class CheckedCart:
    """A cart that passed the checks. Its restaurant may still be closed, see lock_checked_cart."""

    id: UUID
    version: int
    customer: Customer
    restaurant: Restaurant
    delivery: Delivery
    fee_paise: int
    lines: list[Line]
    dish_names: dict[str, str]
    warnings: dict[str, str]  # by dish id, all accepted by the user
    eta_minutes: int


async def get_carts(session: AsyncSession, user_id: UUID) -> list[CartOutput]:
    """Every cart with something in it, the last changed first."""
    carts = await session.scalars(
        _carts_of(user_id).where(Cart.items.any()).order_by(Cart.changed_at.desc(), Cart.id)
    )
    return await _to_outputs(session, user_id, carts.all())


async def add_item(
    session: AsyncSession, user_id: UUID, data: AddItemInput, *, allow_unsafe: bool = False
) -> CartOutput:
    """Add a dish to its restaurant's cart, and return that cart.

    Only the web app may set allow_unsafe, which lets a user accept a warning.
    """
    dish = (await get_dishes(session, [data.dish_id])).get(data.dish_id)
    if dish is None:
        raise NotFoundError("Dish not found")
    await session.execute(
        insert(Cart)
        .values(user_id=user_id, restaurant_id=dish.restaurant_id)
        .on_conflict_do_nothing(index_elements=["user_id", "restaurant_id"])
    )
    cart = await _lock_cart(session, user_id, dish.restaurant_id)
    item = _find_item(cart, data.dish_id)
    quantity = data.quantity + (item.quantity if item else 0)
    if quantity > MAX_QUANTITY:
        raise ConflictError(f"You can order at most {MAX_QUANTITY} of a dish")
    if item:
        item.quantity = quantity
    else:
        item = CartItem(dish_id=data.dish_id, quantity=quantity)
        cart.items.append(item)
    return await _save_item(session, cart, item, data.accept_warning, allow_unsafe)


async def change_quantity(
    session: AsyncSession,
    user_id: UUID,
    dish_id: str,
    data: ChangeQuantityInput,
    *,
    allow_unsafe: bool = False,
) -> CartOutput:
    cart, item = await _lock_item(session, user_id, dish_id)
    item.quantity = data.quantity
    return await _save_item(session, cart, item, data.accept_warning, allow_unsafe)


async def remove_item(session: AsyncSession, user_id: UUID, dish_id: str) -> CartOutput:
    """Remove a dish. This skips the checks, so a cart with a problem can always be fixed."""
    cart, item = await _lock_item(session, user_id, dish_id)
    cart.items.remove(item)
    return await _save(session, cart)


async def clear_cart(session: AsyncSession, user_id: UUID, restaurant_id: str) -> None:
    """Empty the cart at one restaurant. Carts at others stay."""
    if cart := await _lock_cart(session, user_id, restaurant_id):
        cart.items.clear()
        await _save(session, cart)


async def lock_checked_cart(
    session: AsyncSession,
    user_id: UUID,
    restaurant_id: str | None,
    *,
    allow_unsafe: bool = False,
) -> CheckedCart:
    """Check a cart can be ordered, and block changes to it until the transaction ends.

    Without a restaurant_id, this is the cart changed last. Without allow_unsafe, even a dish whose
    warning the user accepted in the web app is refused.
    """
    if restaurant_id is None:
        restaurant_id = await session.scalar(
            select(Cart.restaurant_id)
            .where(Cart.user_id == user_id, Cart.items.any())
            .order_by(Cart.changed_at.desc(), Cart.id)
            .limit(1)
        )
    cart = await _lock_cart(session, user_id, restaurant_id) if restaurant_id else None
    if cart is None:
        raise ConflictError("Your cart is empty")
    checked = await _check(session, cart, allow_unsafe=allow_unsafe)
    if not checked.restaurant.is_open:
        raise ConflictError(f"{checked.restaurant.name} is closed right now")
    return checked


async def lock_cart_by_id(session: AsyncSession, cart_id: UUID) -> Cart:
    """Other changes to this cart wait until the transaction ends."""
    return (await session.scalars(_locked(select(Cart).where(Cart.id == cart_id)))).one()


async def empty_after_order(session: AsyncSession, cart_id: UUID) -> None:
    """Empty the cart as part of placing an order. The caller commits."""
    cart = await lock_cart_by_id(session, cart_id)
    cart.items.clear()
    _mark_changed(cart)


def _carts_of(user_id: UUID) -> Select[tuple[Cart]]:
    return (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(selectinload(Cart.items), selectinload(Cart.restaurant))
    )


def _locked(query: Select[tuple[Cart]]) -> Select[tuple[Cart]]:
    return (
        query.options(selectinload(Cart.items), selectinload(Cart.restaurant))
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def _lock_cart(session: AsyncSession, user_id: UUID, restaurant_id: str) -> Cart | None:
    return await session.scalar(
        _locked(select(Cart).where(Cart.user_id == user_id, Cart.restaurant_id == restaurant_id))
    )


async def _lock_item(session: AsyncSession, user_id: UUID, dish_id: str) -> tuple[Cart, CartItem]:
    """Find a dish in the user's carts, and lock the cart it is in."""
    dish = (await get_dishes(session, [dish_id])).get(dish_id)
    cart = await _lock_cart(session, user_id, dish.restaurant_id) if dish else None
    item = _find_item(cart, dish_id) if cart else None
    if item is None:
        raise NotFoundError("This dish isn't in your cart")
    return cart, item


async def _save_item(
    session: AsyncSession,
    cart: Cart,
    item: CartItem,
    accept_warning: str | None,
    allow_unsafe: bool,
) -> CartOutput:
    if accept_warning is not None:
        item.accepted_warning = accept_warning
    # Another dish may need a new confirmation. Ignore it here, or two such dishes would block
    # each other from being confirmed. Previewing checks them all.
    checked = await _check(session, cart, allow_unsafe=allow_unsafe, only_dish_id=item.dish_id)
    item.accepted_warning = checked.warnings.get(item.dish_id)  # nothing to accept if it is safe
    return await _save(session, cart)


async def _save(session: AsyncSession, cart: Cart) -> CartOutput:
    _mark_changed(cart)
    await session.commit()
    return (await _to_outputs(session, cart.user_id, [cart]))[0]


def _mark_changed(cart: Cart) -> None:
    cart.version += 1  # makes previews of the old cart unusable
    cart.changed_at = clock.now()


async def _check(
    session: AsyncSession, cart: Cart, *, allow_unsafe: bool, only_dish_id: str | None = None
) -> CheckedCart:
    """Apply every rule but one. Adding, previewing and placing all go through here.

    A closed restaurant isn't checked, so a cart can be filled before it opens.
    lock_checked_cart refuses to order from one.
    only_dish_id limits the safety check to that dish.
    """
    if not cart.items:
        raise ConflictError("Your cart is empty")
    dishes = await get_dishes(session, [item.dish_id for item in cart.items])
    customer = await get_customer(session, cart.user_id)

    warnings: dict[str, str] = {}
    for item in cart.items:
        dish = dishes[item.dish_id]
        if reason := unsafe_reason(dish, customer.diet, customer.allergens):
            warnings[dish.id] = reason
            accepted = allow_unsafe and item.accepted_warning == reason
            if not accepted and only_dish_id in (None, dish.id):
                raise UnsafeDishError(
                    f"{dish.name} isn't safe for you. {reason}.", dish_id=dish.id, warning=reason
                )
        if not dish.is_available:
            raise ConflictError(f"{dish.name} isn't available right now")

    restaurant = cart.restaurant
    delivery = plan_delivery(await load_fee_tiers(session), restaurant, customer.location)
    if delivery.fee_paise is None:
        raise ConflictError(f"{restaurant.name} is too far away to deliver to you")

    return CheckedCart(
        id=cart.id,
        version=cart.version,
        customer=customer,
        restaurant=restaurant,
        delivery=delivery,
        fee_paise=delivery.fee_paise,
        lines=[
            Line(item.dish_id, dishes[item.dish_id].price_paise, item.quantity)
            for item in cart.items
        ],
        dish_names={dish.id: dish.name for dish in dishes.values()},
        warnings=warnings,
        eta_minutes=max(dish.prep_minutes for dish in dishes.values()) + delivery.travel_minutes,
    )


def _find_item(cart: Cart, dish_id: str) -> CartItem | None:
    return next((item for item in cart.items if item.dish_id == dish_id), None)


async def _to_outputs(
    session: AsyncSession, user_id: UUID, carts: Sequence[Cart]
) -> list[CartOutput]:
    dishes = await get_dishes(session, [item.dish_id for cart in carts for item in cart.items])
    customer = await get_customer(session, user_id)

    def to_item(item: CartItem) -> CartItemOutput:
        dish = dishes[item.dish_id]
        reason = unsafe_reason(dish, customer.diet, customer.allergens)
        return CartItemOutput(
            dish_id=dish.id,
            name=dish.name,
            quantity=item.quantity,
            unit_price=rupees(dish.price_paise),
            line_total=rupees(dish.price_paise * item.quantity),
            unsafe_reason=reason,
            needs_confirmation=reason not in (None, item.accepted_warning),
        )

    return [
        CartOutput(
            restaurant=CartRestaurant(
                id=cart.restaurant.id, name=cart.restaurant.name, is_open=cart.restaurant.is_open
            ),
            items=[to_item(item) for item in cart.items],
            item_total=rupees(
                sum(dishes[item.dish_id].price_paise * item.quantity for item in cart.items)
            ),
        )
        for cart in carts
    ]
