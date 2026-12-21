from collections.abc import Sequence
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.cart.service import CheckedCart, empty_after_order, lock_cart, lock_checked_cart
from app.catalog.models import Restaurant
from app.catalog.service import get_dishes
from app.core import clock
from app.core.errors import ConflictError, NotFoundError
from app.core.money import rupees
from app.orders.models import Order, OrderPreview, OrderPreviewItem
from app.orders.schemas import BillOutput, OrderLine, OrderOutput, PreviewOutput
from app.orders.status import CANCELLABLE, plan_stages, status_at
from app.pricing.models import Offer
from app.pricing.service import (
    Bill,
    OfferRule,
    find_coupon,
    get_offer_titles,
    load_automatic_offers,
    make_bill,
    why_not_applicable,
)

PREVIEW_LIFETIME = timedelta(minutes=10)
RECENT_ORDERS = 20


async def preview_order(
    session: AsyncSession, user_id: UUID, coupon_code: str | None, *, allow_unsafe: bool = False
) -> PreviewOutput:
    """Save exactly what the user is about to confirm, and return its confirmation id.

    Only the web app may set allow_unsafe, here and in place_order.
    """
    now = clock.now()
    cart = await lock_checked_cart(session, user_id, allow_unsafe=allow_unsafe)
    bill = await _make_bill(session, user_id, cart, coupon_code)
    preview = OrderPreview(
        user_id=user_id,
        cart_version=cart.version,
        delivery_address=cart.customer.address,
        delivery_fee_paise=bill.delivery_fee_paise,
        offer_id=bill.offer.id if bill.offer else None,
        discount_paise=bill.discount_paise,
        eta_minutes=cart.eta_minutes,
        created_at=now,
        expires_at=now + PREVIEW_LIFETIME,
        items=[
            OrderPreviewItem(
                dish_id=line.dish_id,
                dish_name=cart.dish_names[line.dish_id],
                unit_price_paise=line.unit_price_paise,
                quantity=line.quantity,
                warning=cart.warnings.get(line.dish_id),
            )
            for line in cart.lines
        ],
    )
    session.add(preview)
    await session.commit()

    budget = cart.customer.default_budget_paise
    return PreviewOutput(
        confirmation_id=preview.id,
        expires_at=preview.expires_at,
        restaurant=cart.restaurant.name,
        items=_lines(preview),
        bill=_bill(preview, bill.offer.title if bill.offer else None),
        delivery_address=preview.delivery_address,
        eta_minutes=preview.eta_minutes,
        over_default_budget=budget is not None and bill.total_paise > budget,
    )


async def place_order(
    session: AsyncSession, user_id: UUID, confirmation_id: UUID, *, allow_unsafe: bool = False
) -> OrderOutput:
    """Turn a preview into an order. Every reason to refuse is checked here, in code."""
    now = clock.now()
    preview = await session.scalar(
        select(OrderPreview).where(
            OrderPreview.id == confirmation_id, OrderPreview.user_id == user_id
        )
    )
    if preview is None:
        raise NotFoundError("Unknown confirmation id. Preview the order first")
    if now >= preview.expires_at:
        raise ConflictError("This confirmation has expired. Preview the order again")

    # Two requests with the same id wait for each other here, so the second sees the first's order.
    await lock_cart(session, user_id)
    if await _is_used(session, confirmation_id):
        raise ConflictError("This order has already been placed")
    cart = await lock_checked_cart(session, user_id, allow_unsafe=allow_unsafe)
    if cart.version != preview.cart_version:
        raise ConflictError("Your cart has changed. Preview the order again")
    # The order uses the preview's address and fee, so they must still be right.
    if (cart.customer.address, cart.fee_paise) != (
        preview.delivery_address,
        preview.delivery_fee_paise,
    ):
        raise ConflictError("Your delivery address or fee has changed. Preview the order again")

    order = Order(user_id=user_id, preview_id=preview.id, **plan_stages(now))
    session.add(order)
    await empty_after_order(session, user_id)
    await session.commit()
    return await get_order(session, user_id, order.id)


async def list_orders(session: AsyncSession, user_id: UUID) -> list[OrderOutput]:
    orders = await session.scalars(
        _orders_of(user_id).order_by(Order.placed_at.desc()).limit(RECENT_ORDERS)
    )
    return await _to_outputs(session, orders.all())


async def get_order(session: AsyncSession, user_id: UUID, order_id: UUID) -> OrderOutput:
    order = await _find_order(session, user_id, order_id)
    return (await _to_outputs(session, [order]))[0]


async def cancel_order(session: AsyncSession, user_id: UUID, order_id: UUID) -> OrderOutput:
    order = await _find_order(session, user_id, order_id, lock=True)
    now = clock.now()
    status = status_at(order, now)
    if status not in CANCELLABLE:
        raise ConflictError(f"This order can't be cancelled, because it is {status.value}")
    order.cancelled_at = now
    await session.commit()
    return (await _to_outputs(session, [order]))[0]


async def _make_bill(
    session: AsyncSession, user_id: UUID, cart: CheckedCart, coupon_code: str | None
) -> Bill:
    now = clock.now()
    if coupon_code is None:
        rules = [
            rule
            for rule in await load_automatic_offers(session, now)
            if not await _is_used_up(session, user_id, rule.offer)
        ]
    else:
        rule = await find_coupon(session, coupon_code, now)
        await _require_applicable(session, user_id, cart, rule)
        rules = [rule]
    return make_bill(cart.lines, cart.restaurant.id, cart.fee_paise, rules)


async def _require_applicable(
    session: AsyncSession, user_id: UUID, cart: CheckedCart, rule: OfferRule
) -> None:
    reason = why_not_applicable(rule, cart.lines, cart.restaurant.id)
    if reason is None and await _is_used_up(session, user_id, rule.offer):
        reason = "You have already used it"
    if reason:
        raise ConflictError(f"You can't use coupon {rule.offer.code}. {reason}")


async def _is_used_up(session: AsyncSession, user_id: UUID, offer: Offer) -> bool:
    if offer.max_uses_per_user is None:
        return False
    uses = await session.scalar(
        select(func.count())
        .select_from(Order)
        .join(Order.preview)
        .where(
            Order.user_id == user_id,
            Order.cancelled_at.is_(None),
            OrderPreview.offer_id == offer.id,
        )
    )
    return (uses or 0) >= offer.max_uses_per_user


async def _is_used(session: AsyncSession, preview_id: UUID) -> bool:
    return bool(await session.scalar(select(Order.id).where(Order.preview_id == preview_id)))


def _orders_of(user_id: UUID):
    return (
        select(Order)
        .where(Order.user_id == user_id)
        .options(joinedload(Order.preview).selectinload(OrderPreview.items))
    )


async def _find_order(
    session: AsyncSession, user_id: UUID, order_id: UUID, *, lock: bool = False
) -> Order:
    query = _orders_of(user_id).where(Order.id == order_id)
    if lock:
        query = query.with_for_update(of=Order)
    order = await session.scalar(query)
    if order is None:
        raise NotFoundError("Order not found")
    return order


async def _to_outputs(session: AsyncSession, orders: Sequence[Order]) -> list[OrderOutput]:
    now = clock.now()
    dishes = await get_dishes(
        session, {item.dish_id for order in orders for item in order.preview.items}
    )
    titles = await get_offer_titles(
        session, {order.preview.offer_id for order in orders if order.preview.offer_id}
    )

    def restaurant_of(order: Order) -> Restaurant:
        return dishes[order.preview.items[0].dish_id].restaurant

    return [
        OrderOutput(
            id=order.id,
            status=status_at(order, now),
            can_cancel=status_at(order, now) in CANCELLABLE,
            restaurant=restaurant_of(order).name,
            restaurant_id=restaurant_of(order).id,
            items=_lines(order.preview),
            bill=_bill(order.preview, titles.get(order.preview.offer_id)),
            delivery_address=order.preview.delivery_address,
            eta_minutes=order.preview.eta_minutes,
            placed_at=order.placed_at,
            cancelled_at=order.cancelled_at,
        )
        for order in orders
    ]


def _lines(preview: OrderPreview) -> list[OrderLine]:
    return [
        OrderLine(
            dish_id=item.dish_id,
            name=item.dish_name,
            quantity=item.quantity,
            unit_price=rupees(item.unit_price_paise),
            line_total=rupees(item.unit_price_paise * item.quantity),
            warning=item.warning,
        )
        for item in preview.items
    ]


def _bill(preview: OrderPreview, offer_title: str | None) -> BillOutput:
    item_total = sum(item.unit_price_paise * item.quantity for item in preview.items)
    total = item_total + preview.delivery_fee_paise - preview.discount_paise
    return BillOutput(
        item_total=rupees(item_total),
        delivery_fee=rupees(preview.delivery_fee_paise),
        discount=rupees(preview.discount_paise),
        offer=offer_title,
        total=rupees(total),
    )
