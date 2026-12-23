from collections.abc import AsyncIterable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.sse import EventSourceResponse

from app.auth.dependencies import CurrentUser
from app.core.dependencies import Session
from app.orders import service
from app.orders.schemas import OrderOutput, PlaceOrderInput, PreviewInput, PreviewOutput

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/preview")
async def preview_order(data: PreviewInput, user: CurrentUser, session: Session) -> PreviewOutput:
    """Show the final bill for one restaurant's cart, and get the confirmation id to order it."""
    return await service.preview_order(
        session, user.id, data.coupon_code, data.restaurant_id, allow_unsafe=True
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def place_order(data: PlaceOrderInput, user: CurrentUser, session: Session) -> OrderOutput:
    # Here the user pressed "Place order" themselves, so nothing is left to ask, whatever the total.
    return await service.place_order(
        session, user.id, data.confirmation_id, allow_unsafe=True, by_hand=True
    )


@router.get("")
async def list_orders(user: CurrentUser, session: Session) -> list[OrderOutput]:
    """The latest 20 orders, newest first."""
    return await service.list_orders(session, user.id)


@router.get("/{order_id}")
async def track_order(order_id: UUID, user: CurrentUser, session: Session) -> OrderOutput:
    return await service.get_order(session, user.id, order_id)


async def _find_watched(order_id: UUID, user: CurrentUser, session: Session) -> OrderOutput:
    """Runs before the stream starts, so that a wrong id is still an ordinary 404."""
    order = await service.get_order(session, user.id, order_id)
    await session.close()  # or it would hold a connection for as long as someone watches
    return order


@router.get("/{order_id}/events", response_class=EventSourceResponse)
async def watch_order(
    user: CurrentUser, order: Annotated[OrderOutput, Depends(_find_watched)]
) -> AsyncIterable[OrderOutput]:
    """Send the order now and at each change of status, until it is delivered or cancelled."""
    async for change in service.watch_order(user.id, order.id):
        yield change


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: UUID, user: CurrentUser, session: Session) -> OrderOutput:
    return await service.cancel_order(session, user.id, order_id)
