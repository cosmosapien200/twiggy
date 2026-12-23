from fastapi import APIRouter

from app.auth.dependencies import CurrentUser
from app.cart import service
from app.cart.schemas import AddItemInput, CartOutput, ChangeQuantityInput
from app.core.dependencies import Session
from app.core.types import CatalogId

router = APIRouter(prefix="/carts", tags=["carts"])

# Every change returns all the carts, so the web app never has to work out what changed.


@router.get("")
async def list_carts(user: CurrentUser, session: Session) -> list[CartOutput]:
    """One cart for each restaurant the user has picked dishes from, the last changed first."""
    return await service.get_carts(session, user.id)


@router.delete("/{restaurant_id}")
async def clear_cart(
    restaurant_id: CatalogId, user: CurrentUser, session: Session
) -> list[CartOutput]:
    await service.clear_cart(session, user.id, restaurant_id)
    return await service.get_carts(session, user.id)


@router.post("/items")
async def add_item(data: AddItemInput, user: CurrentUser, session: Session) -> list[CartOutput]:
    """Add a dish to its restaurant's cart, or more of one that is already there.

    An unsafe dish is refused with a warning. If the user accepts it, send it in accept_warning.
    """
    await service.add_item(session, user.id, data, allow_unsafe=True)
    return await service.get_carts(session, user.id)


@router.put("/items/{dish_id}")
async def change_quantity(
    dish_id: CatalogId, data: ChangeQuantityInput, user: CurrentUser, session: Session
) -> list[CartOutput]:
    await service.change_quantity(session, user.id, dish_id, data, allow_unsafe=True)
    return await service.get_carts(session, user.id)


@router.delete("/items/{dish_id}")
async def remove_item(dish_id: CatalogId, user: CurrentUser, session: Session) -> list[CartOutput]:
    await service.remove_item(session, user.id, dish_id)
    return await service.get_carts(session, user.id)
