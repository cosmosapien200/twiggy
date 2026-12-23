import asyncio
from collections.abc import AsyncIterator, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.auth.models import User
from app.cart.service import (
    CheckedCart,
    empty_after_order,
    lock_cart_by_id,
    lock_checked_cart,
)
from app.catalog.models import Restaurant
from app.catalog.service import get_dishes
from app.core import clock, db
from app.core.errors import ConflictError, NotAgreedError, NotFoundError
from app.core.money import rupees, show_rupees
from app.orders.models import Order, OrderPreview, OrderPreviewItem
from app.orders.schemas import BillOutput, CouponOption, OrderLine, OrderOutput, PreviewOutput
from app.orders.status import CANCELLABLE, FINISHED, next_change, plan_stages, status_at
from app.pricing.models import Offer
from app.pricing.service import (
    Bill,
    OfferRule,
    find_coupon,
    get_offer_titles,
    load_automatic_offers,
    load_coupons,
    make_bill,
    why_not_applicable,
)
from app.profile.service import Customer, end_budget, get_customer

PREVIEW_LIFETIME = timedelta(minutes=10)
RECENT_ORDERS = 20
WATCH_SECONDS = 5  # how long a cancellation can go unnoticed by someone watching the order
LARGE_ORDER_PAISE = 200_000  # above this, an agent must ask the user a second time


async def preview_order(
    session: AsyncSession,
    user_id: UUID,
    coupon_code: str | None,
    restaurant_id: str | None = None,
    *,
    allow_unsafe: bool = False,
) -> PreviewOutput:
    """Save exactly what the user is about to confirm, and return its confirmation id.

    One restaurant's cart is ordered at a time. Without a restaurant_id, it is the one changed last.
    Only the web app may set allow_unsafe, here and in place_order.
    """
    now = clock.now()
    cart = await lock_checked_cart(session, user_id, restaurant_id, allow_unsafe=allow_unsafe)
    bill = await _make_bill(session, user_id, cart, coupon_code)
    preview = OrderPreview(
        user_id=user_id,
        cart_id=cart.id,
        cart_version=cart.version,
        delivery_address=cart.customer.address,
        delivery_fee_paise=bill.delivery_fee_paise,
        offer_id=bill.offer.id if bill.offer else None,
        discount_paise=bill.discount_paise,
        eta_minutes=cart.eta_minutes,
        known_budget_paise=cart.customer.known_budget_paise,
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

    return PreviewOutput(
        confirmation_id=preview.id,
        expires_at=preview.expires_at,
        restaurant=cart.restaurant.name,
        restaurant_id=cart.restaurant.id,
        items=_lines(preview),
        bill=_bill(preview, bill.offer.title if bill.offer else None),
        delivery_address=preview.delivery_address,
        eta_minutes=preview.eta_minutes,
        budget=_whole_rupees(cart.customer.budget_paise),
        budget_raised_from=_whole_rupees(cart.customer.budget_raised_from_paise),
        over_budget_by=rupees(_over_budget(bill.total_paise, cart.customer)),
        is_large=bill.total_paise > LARGE_ORDER_PAISE,
        cheaper_coupons=await _find_cheaper_coupons(session, user_id, cart, bill),
    )


@dataclass(frozen=True)
class BillFacts:
    """What a user agrees to when they say yes to a preview."""

    confirmation_id: UUID
    restaurant_id: str
    quantities: dict[str, int]  # by dish id
    cart_version: int
    address: str
    total_paise: int
    known_budget_paise: int | None
    created_at: datetime
    expires_at: datetime
    asked_again_at: datetime | None
    ordered_at: datetime | None


async def get_bill_facts(
    session: AsyncSession, user_id: UUID, confirmation_ids: Collection[UUID]
) -> dict[UUID, BillFacts]:
    """The user's previews among these, by confirmation id. Others are left out."""
    rows = await session.execute(
        select(OrderPreview, Order.placed_at)
        .outerjoin(Order, Order.preview_id == OrderPreview.id)
        .where(OrderPreview.id.in_(confirmation_ids), OrderPreview.user_id == user_id)
        .options(selectinload(OrderPreview.items))
    )
    previews = rows.all()
    dishes = await get_dishes(
        session, {item.dish_id for preview, _ in previews for item in preview.items}
    )
    return {
        preview.id: BillFacts(
            confirmation_id=preview.id,
            restaurant_id=dishes[preview.items[0].dish_id].restaurant_id,
            quantities={item.dish_id: item.quantity for item in preview.items},
            cart_version=preview.cart_version,
            address=preview.delivery_address,
            total_paise=_total_paise(preview),
            known_budget_paise=preview.known_budget_paise,
            created_at=preview.created_at,
            expires_at=preview.expires_at,
            asked_again_at=preview.asked_again_at,
            ordered_at=placed_at,
        )
        for preview, placed_at in previews
    }


async def get_question(session: AsyncSession, user_id: UUID, confirmation_id: UUID) -> str | None:
    """What to ask the user before an agent may place this order, if anything."""
    preview = await _find_preview(session, user_id, confirmation_id)
    if preview is None or clock.now() >= preview.expires_at:
        return None  # place_order will say what is wrong
    total = _total_paise(preview)
    customer = await get_customer(session, user_id)
    over = _over_budget(total, customer)
    if not over and total <= LARGE_ORDER_PAISE:
        return None
    return f"This order comes to {show_rupees(total)}{_describe_over(over, customer)}. Place it?"


async def place_order(
    session: AsyncSession,
    user_id: UUID,
    confirmation_id: UUID,
    *,
    allow_unsafe: bool = False,
    by_hand: bool = False,
    confirmed_again: bool = False,
) -> OrderOutput:
    """Turn a preview into an order. Every reason to refuse is checked here, in code.

    by_hand means the user pressed a button for this order themselves, so its total is their choice.
    Agents can't claim that. They can't go over the budget unless they change it first, and for a
    large order they must be refused once, ask the user, and then send confirmed_again.
    """
    now = clock.now()
    preview = await _find_preview(session, user_id, confirmation_id)
    if preview is None:
        raise NotFoundError("Unknown confirmation id. Preview the order first")
    if now >= preview.expires_at:
        raise ConflictError("This confirmation has expired. Preview the order again")

    # Two requests with the same id wait for each other here, so the second sees the first's order.
    locked = await lock_cart_by_id(session, preview.cart_id)
    if await _is_used(session, confirmation_id):
        raise ConflictError("This order has already been placed")
    cart = await lock_checked_cart(
        session, user_id, locked.restaurant_id, allow_unsafe=allow_unsafe
    )
    if cart.version != preview.cart_version:
        raise ConflictError("Your cart has changed. Preview the order again")
    # The order uses the preview's address and fee, so they must still be right.
    if (cart.customer.address, cart.fee_paise) != (
        preview.delivery_address,
        preview.delivery_fee_paise,
    ):
        raise ConflictError("Your delivery address or fee has changed. Preview the order again")

    if not by_hand:
        await _require_agreed(session, preview, cart.customer, confirmed_again)
    await _require_offer_left(session, user_id, preview)
    order = Order(user_id=user_id, preview_id=preview.id, **plan_stages(now))
    session.add(order)
    await empty_after_order(session, cart.id)
    await end_budget(session, user_id)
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


async def watch_order(user_id: UUID, order_id: UUID) -> AsyncIterator[OrderOutput]:
    """Yield the order now and each time its status changes, until it is delivered or cancelled.

    Stages happen at planned times, so this wakes up for each one. It also looks regularly in
    between, because the order may be cancelled from anywhere. No connection is held while waiting.
    """
    last = None
    while True:
        async with db.SessionLocal() as session:
            order = await _find_order(session, user_id, order_id)
            now = clock.now()
            status = status_at(order, now)
            if status != last:
                last = status
                output = (await _to_outputs(session, [order]))[0]
            else:
                output = None
        if output:
            yield output
        if status in FINISHED:
            return
        until_change = (next_change(order, now) - now).total_seconds()
        await asyncio.sleep(min(until_change, WATCH_SECONDS))


async def cancel_order(session: AsyncSession, user_id: UUID, order_id: UUID) -> OrderOutput:
    order = await _find_order(session, user_id, order_id, lock=True)
    now = clock.now()
    status = status_at(order, now)
    if status not in CANCELLABLE:
        raise ConflictError(f"This order can't be cancelled, because it is {status.value}")
    order.cancelled_at = now
    await session.commit()
    return (await _to_outputs(session, [order]))[0]


async def _require_agreed(
    session: AsyncSession, preview: OrderPreview, customer: Customer, confirmed_again: bool
) -> None:
    """Refuse an agent's order that is over the budget, or large and not asked about twice.

    The refusal is worded with care: a model once retried at once, without asking, when it
    explained how to. So only a second refusal does.
    """
    total = _total_paise(preview)
    over = _over_budget(total, customer)
    was_asked = preview.asked_again_at is not None
    if not over and (total <= LARGE_ORDER_PAISE or (confirmed_again and was_asked)):
        return
    preview.asked_again_at = clock.now()
    await session.commit()
    message = f"Not placed. The total is {show_rupees(total)}{_describe_over(over, customer)}. "
    if total > LARGE_ORDER_PAISE:
        message += (
            f"Above {show_rupees(LARGE_ORDER_PAISE)} the user must agree twice, and their earlier "
            "yes doesn't count. "
        )
    message += (
        "Don't try again now: tell them the total"
        + (" and their budget" if over else "")
        + ", ask if they are sure, and wait for their reply"
    )
    if over and was_asked:
        message += ". If they have already agreed since you asked, call set_budget first"
    raise NotAgreedError(message)


def _whole_rupees(budget_paise: int | None) -> int | None:
    return budget_paise // 100 if budget_paise else None


def _over_budget(total_paise: int, customer: Customer) -> int:
    """How far a total is above the user's budget, in paise."""
    return 0 if customer.budget_paise is None else max(0, total_paise - customer.budget_paise)


def _describe_over(over_paise: int, customer: Customer) -> str:
    if not over_paise or customer.budget_paise is None:
        return ""
    budget = show_rupees(customer.budget_paise)
    return f", which is {show_rupees(over_paise)} over the budget of {budget}"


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


async def _find_cheaper_coupons(
    session: AsyncSession, user_id: UUID, cart: CheckedCart, bill: Bill
) -> list[CouponOption]:
    cheaper = []
    for rule in await load_coupons(session, clock.now()):
        with_coupon = make_bill(cart.lines, cart.restaurant.id, cart.fee_paise, [rule])
        if with_coupon.total_paise < bill.total_paise and not await _is_used_up(
            session, user_id, rule.offer
        ):
            cheaper.append((with_coupon.total_paise, rule.offer))
    cheaper.sort(key=lambda option: (option[0], option[1].code))
    return [
        CouponOption(
            code=offer.code,
            title=offer.title,
            total=rupees(total),
            works_once=offer.max_uses_per_user == 1,
        )
        for total, offer in cheaper
    ]


async def _require_applicable(
    session: AsyncSession, user_id: UUID, cart: CheckedCart, rule: OfferRule
) -> None:
    reason = why_not_applicable(rule, cart.lines, cart.restaurant.id)
    if reason is None and await _is_used_up(session, user_id, rule.offer):
        reason = "You have already used it"
    if reason:
        raise ConflictError(f"You can't use coupon {rule.offer.code}. {reason}")


async def _require_offer_left(session: AsyncSession, user_id: UUID, preview: OrderPreview) -> None:
    """Stop an offer being used too often, by previewing two carts with it and ordering both."""
    if preview.offer_id is None:
        return
    # Orders from the user's other carts wait here, so they can't both see the offer as unused.
    await session.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))
    if await _is_used_up(session, user_id, await session.get_one(Offer, preview.offer_id)):
        raise ConflictError("You have already used this bill's offer. Preview the order again")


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


async def _find_preview(
    session: AsyncSession, user_id: UUID, preview_id: UUID
) -> OrderPreview | None:
    return await session.scalar(
        select(OrderPreview)
        .where(OrderPreview.id == preview_id, OrderPreview.user_id == user_id)
        .options(selectinload(OrderPreview.items))
    )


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


def _item_total_paise(preview: OrderPreview) -> int:
    return sum(item.unit_price_paise * item.quantity for item in preview.items)


def _total_paise(preview: OrderPreview) -> int:
    return _item_total_paise(preview) + preview.delivery_fee_paise - preview.discount_paise


def _bill(preview: OrderPreview, offer_title: str | None) -> BillOutput:
    return BillOutput(
        item_total=rupees(_item_total_paise(preview)),
        delivery_fee=rupees(preview.delivery_fee_paise),
        discount=rupees(preview.discount_paise),
        offer=offer_title,
        total=rupees(_total_paise(preview)),
    )
