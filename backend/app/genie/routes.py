from collections.abc import AsyncIterable, AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.sse import EventSourceResponse

from app.auth.dependencies import CurrentToken, CurrentUser
from app.core.dependencies import Session
from app.genie import service
from app.genie.schemas import ChatOutput, ChatRulesOutput, MessageInput, OrderInput, StreamEvent
from app.genie.turn import Turn
from app.orders.schemas import OrderOutput
from app.safety.types import Allergen, Diet

router = APIRouter(prefix="/genie", tags=["genie"])


@router.get("/chat")
async def get_current_chat(user: CurrentUser, session: Session) -> ChatOutput | None:
    """The user's latest chat, or null if they have never had one."""
    return await service.get_current_chat(session, user.id)


@router.post("/chats", status_code=status.HTTP_201_CREATED)
async def start_chat(user: CurrentUser, session: Session) -> ChatOutput:
    return await service.start_chat(session, user.id)


async def _start_reply(
    chat_id: UUID,
    data: MessageInput,
    request: Request,
    user: CurrentUser,
    token: CurrentToken,
    session: Session,
) -> AsyncIterator[Turn]:
    """Runs before the stream starts, so that errors here are ordinary ones."""
    turn = await service.start_reply(
        session, user.id, token, request.app.state.mcp_app, chat_id, data
    )
    try:
        yield turn
    finally:  # the reply has ended, or the user pressed stop or closed the page
        service.stop_reply(turn)


@router.post("/chats/{chat_id}/messages", response_class=EventSourceResponse)
async def send_message(turn: Annotated[Turn, Depends(_start_reply)]) -> AsyncIterable[StreamEvent]:
    """Send a message, and stream the reply. To stop it, close the connection."""
    async for event in turn.events():
        yield event


@router.post("/chats/{chat_id}/orders", status_code=status.HTTP_201_CREATED)
async def place_order(
    chat_id: UUID, data: OrderInput, user: CurrentUser, session: Session
) -> OrderOutput:
    """The "Place order" button on a bill. It never involves the model, and allows any total."""
    return await service.place_order(session, user.id, chat_id, data.confirmation_id)


@router.delete("/chats/{chat_id}/rules")
async def forget_rules(
    chat_id: UUID,
    user: CurrentUser,
    session: Session,
    allergens: Annotated[set[Allergen], Query(default_factory=set)],
    diet: Diet | None = None,
) -> ChatRulesOutput:
    """Remove an allergy or diet that was said in this chat. The profile's always stay."""
    return await service.forget_rules(session, user.id, chat_id, allergens, diet)
