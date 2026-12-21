from typing import Annotated

from pydantic import BaseModel, Field

from app.core.types import RowId

MAX_QUANTITY = 20
Quantity = Annotated[int, Field(ge=1, le=MAX_QUANTITY)]


class AddItemInput(BaseModel):
    dish_id: RowId
    quantity: Quantity = 1


class ChangeQuantityInput(BaseModel):
    quantity: Quantity


class CartItemOutput(BaseModel):
    dish_id: int
    name: str
    quantity: int
    unit_price: float  # rupees
    line_total: float


class CartRestaurant(BaseModel):
    id: int
    name: str
    is_open: bool


class CartOutput(BaseModel):
    restaurant: CartRestaurant | None  # null when the cart is empty
    items: list[CartItemOutput]
    item_total: float  # rupees, before delivery and offers
