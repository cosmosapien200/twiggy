from fastapi import APIRouter

from app.auth.dependencies import CurrentUser
from app.cart import service
from app.cart.schemas import AddItemInput, CartOutput, ChangeQuantityInput
from app.core.dependencies import Session
from app.core.types import CatalogId

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("")
async def read_cart(user: CurrentUser, session: Session) -> CartOutput:
    return await service.get_cart(session, user.id)


@router.delete("")
async def clear_cart(user: CurrentUser, session: Session) -> CartOutput:
    return await service.clear_cart(session, user.id)


@router.post("/items")
async def add_item(data: AddItemInput, user: CurrentUser, session: Session) -> CartOutput:
    """Add a dish, or more of one that is already in the cart.

    An unsafe dish is refused with a warning. If the user accepts it, send it in accept_warning.
    """
    return await service.add_item(session, user.id, data, allow_unsafe=True)


@router.put("/items/{dish_id}")
async def change_quantity(
    dish_id: CatalogId, data: ChangeQuantityInput, user: CurrentUser, session: Session
) -> CartOutput:
    return await service.change_quantity(session, user.id, dish_id, data, allow_unsafe=True)


@router.delete("/items/{dish_id}")
async def remove_item(dish_id: CatalogId, user: CurrentUser, session: Session) -> CartOutput:
    return await service.remove_item(session, user.id, dish_id)
