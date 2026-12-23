from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.core.types import CatalogId
from app.orders.status import OrderStatus

CouponCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class PreviewInput(BaseModel):
    restaurant_id: CatalogId | None = None  # whose cart to order, or the one changed last
    coupon_code: CouponCode | None = None


class PlaceOrderInput(BaseModel):
    confirmation_id: UUID


class OrderLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float  # rupees
    line_total: float
    warning: str | None  # why it isn't safe for this user, which they accepted


class BillOutput(BaseModel):
    """In rupees. total = item_total + delivery_fee - discount."""

    item_total: float
    delivery_fee: float
    discount: float
    offer: str | None  # the offer behind the discount
    total: float


class CouponOption(BaseModel):
    code: str
    title: str
    total: float  # rupees, the whole bill if this coupon is used
    works_once: bool  # so it can't also be used on another cart


class PreviewOutput(BaseModel):
    confirmation_id: UUID
    expires_at: datetime
    restaurant: str
    restaurant_id: str
    items: list[OrderLine]
    bill: BillOutput
    delivery_address: str
    eta_minutes: int
    budget: int | None  # rupees for one order, if the user has set any
    budget_raised_from: int | None  # the budget before an agent raised it for this order
    over_budget_by: float  # rupees, or 0
    is_large: bool  # above ₹2,000, so an agent must ask the user a second time
    cheaper_coupons: list[CouponOption]  # only those that lower this bill, cheapest first


class OrderOutput(BaseModel):
    id: UUID
    status: OrderStatus
    can_cancel: bool
    restaurant: str
    restaurant_id: str
    items: list[OrderLine]
    bill: BillOutput
    delivery_address: str
    eta_minutes: int
    placed_at: datetime
    cancelled_at: datetime | None
