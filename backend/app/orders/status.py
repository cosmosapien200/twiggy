"""The order simulator. Stage times are saved when an order is placed, and the status follows from
the clock, so nothing runs in the background."""

from datetime import datetime, timedelta
from enum import StrEnum

from app.orders.models import Order


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


# Sped up for demos: a whole delivery takes 3 minutes.
STAGE_DELAYS = {
    "placed_at": timedelta(0),
    "accepted_at": timedelta(seconds=20),
    "preparing_at": timedelta(seconds=60),
    "out_for_delivery_at": timedelta(seconds=120),
    "delivered_at": timedelta(seconds=180),
}

CANCELLABLE = {OrderStatus.PLACED, OrderStatus.ACCEPTED, OrderStatus.PREPARING}
FINISHED = {OrderStatus.DELIVERED, OrderStatus.CANCELLED}


def plan_stages(placed_at: datetime) -> dict[str, datetime]:
    return {stage: placed_at + delay for stage, delay in STAGE_DELAYS.items()}


def next_change(order: Order, now: datetime) -> datetime:
    """When the next stage begins, or now if there are none left."""
    return min((at for stage in STAGE_DELAYS if (at := getattr(order, stage)) > now), default=now)


def status_at(order: Order, now: datetime) -> OrderStatus:
    if order.cancelled_at is not None:
        return OrderStatus.CANCELLED
    if now >= order.delivered_at:
        return OrderStatus.DELIVERED
    if now >= order.out_for_delivery_at:
        return OrderStatus.OUT_FOR_DELIVERY
    if now >= order.preparing_at:
        return OrderStatus.PREPARING
    if now >= order.accepted_at:
        return OrderStatus.ACCEPTED
    return OrderStatus.PLACED
