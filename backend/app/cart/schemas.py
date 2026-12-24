from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.core.types import CatalogId

MAX_QUANTITY = 1000
Quantity = Annotated[int, Field(ge=1, le=MAX_QUANTITY)]

AcceptedWarning = Annotated[
    Annotated[str, StringConstraints(max_length=500)] | None,
    Field(description="For an unsafe dish: exactly the warning the user saw and accepted"),
]


class AddItemInput(BaseModel):
    dish_id: CatalogId
    quantity: Quantity = 1
    accept_warning: AcceptedWarning = None


class ChangeQuantityInput(BaseModel):
    quantity: Quantity
    accept_warning: AcceptedWarning = None


class CartItemOutput(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float  # rupees
    line_total: float
    unsafe_reason: str | None  # null means it is safe for this user
    needs_confirmation: bool  # unsafe, and the user hasn't accepted the current warning


class CartRestaurant(BaseModel):
    id: str
    name: str
    is_open: bool


class CartOutput(BaseModel):
    """What a user has picked from one restaurant."""

    restaurant: CartRestaurant
    items: list[CartItemOutput]
    item_total: float  # rupees, before delivery and offers
