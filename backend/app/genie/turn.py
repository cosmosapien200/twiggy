import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from app.genie.guard import ChatRules
from app.genie.models import InputType
from app.genie.schemas import (
    BillItem,
    CartEvent,
    DoneEvent,
    GoodbyeEvent,
    Item,
    OptionsItem,
    OrderItem,
    QuestionItem,
    StreamEvent,
    TextItem,
    ThinkingEvent,
    ToolItem,
)
from app.profile.schemas import ProfileOutput


@dataclass
class Turn:
    """One user message and Genie's reply to it, while the reply is being made."""

    user_id: UUID
    chat_id: UUID
    message_id: UUID
    position: int
    text: str
    input_type: InputType
    profile: ProfileOutput
    rules: ChatRules
    seen_dishes: set[str]  # ids from tool results in this chat, so none can be made up
    about_user: str  # for the model

    items: list[Item] = field(default_factory=list)
    tool_calls: int = 0
    waited_seconds: float = 0  # for the model's rate limit
    results: dict[str, Any] = field(default_factory=dict)  # of finished tools, by call id
    # Genie found dishes, but the user hasn't been shown any of them yet.
    has_unshown_dishes: bool = False
    was_told_to_show: bool = False
    # Tools run one at a time, so "add this and show the bill" can't happen in the wrong order.
    # Stopping waits for it too, so an order or a cart change is never cut in half.
    tool_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    is_stopping: bool = False
    cancel_run: Callable[[], None] | None = None

    _events: asyncio.Queue[StreamEvent | None] = field(default_factory=asyncio.Queue)

    def send(self, event: StreamEvent) -> None:
        """Stream an event, and keep it for the saved chat if it belongs there."""
        self._events.put_nowait(event)
        if isinstance(event, OptionsItem | QuestionItem | BillItem | OrderItem | CartEvent):
            self.has_unshown_dishes = False
        if isinstance(event, ThinkingEvent | CartEvent | GoodbyeEvent | DoneEvent):
            return
        if isinstance(event, TextItem) and self.items and isinstance(self.items[-1], TextItem):
            self.items[-1] = TextItem(text=self.items[-1].text + event.text)
            return
        if isinstance(event, ToolItem):
            for index, item in enumerate(self.items):
                if isinstance(item, ToolItem) and item.id == event.id:
                    self.items[index] = event
                    return
        self.items.append(event)

    @property
    def must_show_dishes(self) -> bool:
        """Whether a reply that ends now would leave out the cards. Genie is told only once."""
        return self.has_unshown_dishes and not self.was_told_to_show

    def end(self) -> None:
        self._events.put_nowait(None)

    async def events(self) -> AsyncIterator[StreamEvent]:
        while (event := await self._events.get()) is not None:
            yield event

    async def stop(self) -> None:
        """End the reply early, but let a running tool finish. Does nothing after the end."""
        self.is_stopping = True
        async with self.tool_lock:
            if self.cancel_run:
                self.cancel_run()
