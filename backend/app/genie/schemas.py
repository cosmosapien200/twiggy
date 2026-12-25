from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.core.types import CatalogId
from app.genie.models import InputType
from app.mcp.schemas import AgentDish, AgentPreview, AgentRestaurant
from app.safety.types import Allergen, Diet


class Page(StrEnum):
    """The page of the web app that is open."""

    HOME = "home"
    SEARCH = "search"
    RESTAURANT = "restaurant"
    CHECKOUT = "checkout"
    ORDERS = "orders"
    PROFILE = "profile"


class MessageInput(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    input_type: Literal[InputType.TYPED, InputType.TAP, InputType.HANDS_FREE] = InputType.TYPED
    page: Page | None = None
    restaurant_id: CatalogId | None = Field(None, description="Whose menu is open")


class TranscriptOutput(BaseModel):
    text: str = Field(
        description="What was said. Send it as a message with input_type tap or hands_free"
    )


class OrderInput(BaseModel):
    confirmation_id: UUID


# What a reply is made of. Each is sent when it happens, and saved with the message.


class TextItem(BaseModel):
    """In a stream, these are the next few words, to add to the text before them."""

    type: Literal["text"] = "text"
    text: str


class ToolItem(BaseModel):
    """Something Genie is doing. The same id is sent again when it ends."""

    type: Literal["tool"] = "tool"
    id: UUID
    name: str | None = Field(None, description="The tool. Older chats don't have it")
    label: str
    state: Literal["running", "done", "failed"]


class Option(BaseModel):
    restaurant: AgentRestaurant
    dish: AgentDish


class OptionsItem(BaseModel):
    type: Literal["options"] = "options"
    options: list[Option]


class QuestionItem(BaseModel):
    type: Literal["question"] = "question"
    question: str
    answers: list[str]


class BillItem(BaseModel):
    type: Literal["bill"] = "bill"
    bill: AgentPreview


class RuleItem(BaseModel):
    """An allergy or diet that now applies to this chat. The user can save it or remove it."""

    type: Literal["rule"] = "rule"
    allergens: list[Allergen]
    diet: Diet | None


class OrderItem(BaseModel):
    """Follow it with GET /api/orders/{id}/events, because its status changes."""

    type: Literal["order"] = "order"
    order_id: UUID
    restaurant: str
    total: float  # rupees


class StoppedItem(BaseModel):
    """The user stopped the reply, or closed the page."""

    type: Literal["stopped"] = "stopped"


class ErrorItem(BaseModel):
    type: Literal["error"] = "error"
    message: str


Item = Annotated[
    TextItem
    | ToolItem
    | OptionsItem
    | QuestionItem
    | BillItem
    | RuleItem
    | OrderItem
    | StoppedItem
    | ErrorItem,
    Field(discriminator="type"),
]


# These are only streamed.


class ThinkingEvent(BaseModel):
    """What the model thinks is never sent."""

    type: Literal["thinking"] = "thinking"
    busy: bool = Field(False, description="Waiting because too many people are chatting")


class CartEvent(BaseModel):
    """A cart changed, so load them again."""

    type: Literal["cart"] = "cart"


class GoodbyeEvent(BaseModel):
    """The user is done talking. Turn the microphone off when the reply has been spoken."""

    type: Literal["goodbye"] = "goodbye"


class DoneEvent(BaseModel):
    """The reply is saved, and Genie can take another message."""

    type: Literal["done"] = "done"


StreamEvent = Annotated[
    Item | ThinkingEvent | CartEvent | GoodbyeEvent | DoneEvent,
    Field(discriminator="type"),
]


class ChatRulesOutput(BaseModel):
    """What was said in this chat, on top of the profile."""

    allergens: list[Allergen]
    diet: Diet | None


class ChatMessageOutput(BaseModel):
    id: UUID
    text: str
    input_type: InputType
    created_at: datetime
    items: list[Item]  # Genie's reply. Empty while it is still replying


class ChatOutput(BaseModel):
    id: UUID
    is_replying: bool
    rules: ChatRulesOutput
    messages: list[ChatMessageOutput]
