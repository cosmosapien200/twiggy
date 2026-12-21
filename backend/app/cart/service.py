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
    """A cart that can be ordered right now."""

    version: int
    customer: Customer
    restaurant: Restaurant
    delivery: Delivery
    fee_paise: int
    lines: list[Line]
    dish_names: dict[int, str]
    eta_minutes: int


async def get_cart(session: AsyncSession, user_id: UUID) -> CartOutput:
    cart = await session.scalar(
        select(Cart).where(Cart.user_id == user_id).options(selectinload(Cart.items))
    )
    return await _to_output(session, cart.items if cart else [])


async def add_item(session: AsyncSession, user_id: UUID, data: AddItemInput) -> CartOutput:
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
        cart.items.append(CartItem(dish_id=data.dish_id, quantity=quantity))
    await _check(session, cart)
    return await _save(session, cart)


async def change_quantity(
    session: AsyncSession, user_id: UUID, dish_id: int, quantity: int
) -> CartOutput:
    cart = await lock_cart(session, user_id)
    _require_item(cart, dish_id).quantity = quantity
    await _check(session, cart)
    return await _save(session, cart)


async def remove_item(session: AsyncSession, user_id: UUID, dish_id: int) -> CartOutput:
    """Remove a dish. This skips the checks, so a cart with a problem can always be fixed."""
    cart = await lock_cart(session, user_id)
    cart.items.remove(_require_item(cart, dish_id))
    return await _save(session, cart)


async def clear_cart(session: AsyncSession, user_id: UUID) -> CartOutput:
    cart = await lock_cart(session, user_id)
    cart.items.clear()
    return await _save(session, cart)


async def lock_checked_cart(session: AsyncSession, user_id: UUID) -> CheckedCart:
    """Check the cart can be ordered, and block changes to it until the transaction ends."""
    return await _check(session, await lock_cart(session, user_id))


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


async def _save(session: AsyncSession, cart: Cart) -> CartOutput:
    cart.version += 1  # makes previews of the old cart unusable
    await session.commit()
    return await _to_output(session, cart.items)


async def _check(session: AsyncSession, cart: Cart) -> CheckedCart:
    """Apply every rule for ordering. Adding, previewing and placing all go through here."""
    if not cart.items:
        raise ConflictError("Your cart is empty")
    dishes = await get_dishes(session, [item.dish_id for item in cart.items])
    customer = await get_customer(session, cart.user_id)

    for item in cart.items:
        dish = dishes[item.dish_id]
        if reason := unsafe_reason(dish, customer.diet, customer.allergens):
            raise UnsafeDishError(f"You can't order {dish.name}. {reason}.")
        if not dish.is_available:
            raise ConflictError(f"{dish.name} isn't available right now")

    restaurant = _only_restaurant(cart.items, dishes)
    if not is_open(restaurant, clock.now()):
        raise ConflictError(f"{restaurant.name} is closed right now")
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
        eta_minutes=max(dish.prep_minutes for dish in dishes.values()) + delivery.travel_minutes,
    )


def _only_restaurant(items: Sequence[CartItem], dishes: dict[int, Dish]) -> Restaurant:
    first = dishes[items[0].dish_id].restaurant
    for item in items:
        if dishes[item.dish_id].restaurant_id != first.id:
            raise ConflictError(
                f"Your cart already has dishes from {first.name}. "
                "Clear it to order from another restaurant"
            )
    return first


def _find_item(cart: Cart, dish_id: int) -> CartItem | None:
    return next((item for item in cart.items if item.dish_id == dish_id), None)


def _require_item(cart: Cart, dish_id: int) -> CartItem:
    item = _find_item(cart, dish_id)
    if item is None:
        raise NotFoundError("This dish isn't in your cart")
    return item


async def _to_output(session: AsyncSession, items: Sequence[CartItem]) -> CartOutput:
    if not items:
        return CartOutput(restaurant=None, items=[], item_total=0)
    dishes = await get_dishes(session, [item.dish_id for item in items])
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
            )
            for item in items
        ],
        item_total=rupees(total),
    )
