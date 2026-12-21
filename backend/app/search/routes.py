from typing import Annotated

from fastapi import APIRouter, Query

from app.auth.dependencies import CurrentUser
from app.core.dependencies import Session
from app.core.types import CatalogId
from app.search import service
from app.search.schemas import DishType, MenuOutput, SearchInput, SearchOutput

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


@router.get("")
async def search_restaurants(
    wanted: Annotated[SearchInput, Query()], user: CurrentUser, session: Session
) -> SearchOutput:
    return await service.search(session, user.id, wanted, allow_unsafe=True)


@router.get("/dish-types")
async def list_dish_types(user: CurrentUser, session: Session) -> list[DishType]:
    return await service.list_dish_types(session, user.id)


@router.get("/{restaurant_id}/menu")
async def read_menu(restaurant_id: CatalogId, user: CurrentUser, session: Session) -> MenuOutput:
    return await service.get_menu(session, user.id, restaurant_id)
