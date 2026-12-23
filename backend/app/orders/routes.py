from uuid import UUID

from fastapi import APIRouter, status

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
    # Here the user pressed "Place order" themselves, so large orders need no second question.
    return await service.place_order(
        session, user.id, data.confirmation_id, allow_unsafe=True, allow_large=True
    )


@router.get("")
async def list_orders(user: CurrentUser, session: Session) -> list[OrderOutput]:
    """The latest 20 orders, newest first."""
    return await service.list_orders(session, user.id)


@router.get("/{order_id}")
async def track_order(order_id: UUID, user: CurrentUser, session: Session) -> OrderOutput:
    return await service.get_order(session, user.id, order_id)


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: UUID, user: CurrentUser, session: Session) -> OrderOutput:
    return await service.cancel_order(session, user.id, order_id)
