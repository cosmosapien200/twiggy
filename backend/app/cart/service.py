from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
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
from app.catalog.models import Dish, Restaurant
from app.catalog.service import get_dishes, is_open, unsafe_reason
from app.core import clock
from app.core.errors import ConflictError, NotFoundError, UnsafeDishError
from app.core.money import rupees
from app.pricing.service import Delivery, Line, load_fee_tiers, plan_delivery
from app.profile.service import Customer, get_customer


@dataclass(frozen=True)
class CheckedCart:
    """A cart that passed the checks. Its restaurant may still be closed, see lock_checked_cart."""

    version: int
    customer: Customer
    restaurant: Restaurant
    delivery: Delivery
    fee_paise: int
    lines: list[Line]
    dish_names: dict[str, str]
    warnings: dict[str, str]  # by dish id, all accepted by the user
    eta_minutes: int


async def get_cart(session: AsyncSession, user_id: UUID) -> CartOutput:
    cart = await session.scalar(
        select(Cart).where(Cart.user_id == user_id).options(selectinload(Cart.items))
    )
    return await _to_output(session, user_id, cart.items if cart else [])


async def add_item(
    session: AsyncSession, user_id: UUID, data: AddItemInput, *, allow_unsafe: bool = False
) -> CartOutput:
    """Add a dish. Only the web app may set allow_unsafe, which lets a user accept a warning."""
    if not await get_dishes(session, [data.dish_id]):
        raise NotFoundError("Dish not found")
    cart = await lock_cart(session, user_id)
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
    cart = await lock_cart(session, user_id)
    item = _require_item(cart, dish_id)
    item.quantity = data.quantity
    return await _save_item(session, cart, item, data.accept_warning, allow_unsafe)


async def remove_item(session: AsyncSession, user_id: UUID, dish_id: str) -> CartOutput:
    """Remove a dish. This skips the checks, so a cart with a problem can always be fixed."""
    cart = await lock_cart(session, user_id)
    cart.items.remove(_require_item(cart, dish_id))
    return await _save(session, cart)


async def clear_cart(session: AsyncSession, user_id: UUID) -> CartOutput:
    cart = await lock_cart(session, user_id)
    cart.items.clear()
    return await _save(session, cart)


async def lock_checked_cart(
    session: AsyncSession, user_id: UUID, *, allow_unsafe: bool = False
) -> CheckedCart:
    """Check the cart can be ordered, and block changes to it until the transaction ends.

    Without allow_unsafe, even a dish whose warning the user accepted in the web app is refused.
    """
    checked = await _check(session, await lock_cart(session, user_id), allow_unsafe=allow_unsafe)
    if not is_open(checked.restaurant, clock.now()):
        raise ConflictError(f"{checked.restaurant.name} is closed right now")
    return checked


async def empty_after_order(session: AsyncSession, user_id: UUID) -> None:
    """Empty the cart as part of placing an order. The caller commits."""
    cart = await lock_cart(session, user_id)
    cart.items.clear()
    cart.version += 1


async def lock_cart(session: AsyncSession, user_id: UUID) -> Cart:
    """Get the user's cart, creating it if needed. Other changes to it wait for this one."""
    await session.execute(
        insert(Cart).values(user_id=user_id).on_conflict_do_nothing(index_elements=["user_id"])
    )
    return (
        await session.scalars(
            select(Cart)
            .where(Cart.user_id == user_id)
            .options(selectinload(Cart.items))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()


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
    cart.version += 1  # makes previews of the old cart unusable
    await session.commit()
    return await _to_output(session, cart.user_id, cart.items)


async def _check(
    session: AsyncSession, cart: Cart, *, allow_unsafe: bool, only_dish_id: str | None = None
) -> CheckedCart:
    """Apply every rule except opening hours. Adding, previewing and placing all go through here.

    A cart can be filled while the restaurant is closed. Only ordering has to wait.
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

    restaurant = _only_restaurant(cart.items, dishes)
    delivery = plan_delivery(await load_fee_tiers(session), restaurant, customer.location)
    if delivery.fee_paise is None:
        raise ConflictError(f"{restaurant.name} is too far away to deliver to you")

    return CheckedCart(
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


def _only_restaurant(items: Sequence[CartItem], dishes: dict[str, Dish]) -> Restaurant:
    first = dishes[items[0].dish_id].restaurant
    for item in items:
        if dishes[item.dish_id].restaurant_id != first.id:
            raise ConflictError(
                f"Your cart already has dishes from {first.name}. "
                "Clear it to order from another restaurant"
            )
    return first


def _find_item(cart: Cart, dish_id: str) -> CartItem | None:
    return next((item for item in cart.items if item.dish_id == dish_id), None)


def _require_item(cart: Cart, dish_id: str) -> CartItem:
    item = _find_item(cart, dish_id)
    if item is None:
        raise NotFoundError("This dish isn't in your cart")
    return item


async def _to_output(session: AsyncSession, user_id: UUID, items: Sequence[CartItem]) -> CartOutput:
    if not items:
        return CartOutput(restaurant=None, items=[], item_total=0)
    dishes = await get_dishes(session, [item.dish_id for item in items])
    customer = await get_customer(session, user_id)
    reasons = {
        dish.id: unsafe_reason(dish, customer.diet, customer.allergens) for dish in dishes.values()
    }
    restaurant = dishes[items[0].dish_id].restaurant
    total = sum(dishes[item.dish_id].price_paise * item.quantity for item in items)
    return CartOutput(
        restaurant=CartRestaurant(
            id=restaurant.id, name=restaurant.name, is_open=is_open(restaurant, clock.now())
        ),
        items=[
            CartItemOutput(
                dish_id=item.dish_id,
                name=dishes[item.dish_id].name,
                quantity=item.quantity,
                unit_price=rupees(dishes[item.dish_id].price_paise),
                line_total=rupees(dishes[item.dish_id].price_paise * item.quantity),
                unsafe_reason=reasons[item.dish_id],
                needs_confirmation=reasons[item.dish_id] not in (None, item.accepted_warning),
            )
            for item in items
        ],
        item_total=rupees(total),
    )
