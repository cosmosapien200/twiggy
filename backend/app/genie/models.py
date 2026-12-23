from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, enum_type
from app.safety.types import Allergen, Diet


class InputType(StrEnum):
    """How the user gave their message."""

    TYPED = "typed"
    TAP = "tap"  # tap to talk
    HANDS_FREE = "hands_free"
    BUTTON = "button"  # they pressed "Place order"


class Chat(Base):
    __tablename__ = "chats"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Blocks a second message while Genie replies. It has an end, so a crash can't block forever.
    replying_until: Mapped[datetime | None]
    # A diet said in this chat, if it is stricter than the profile's was.
    extra_diet: Mapped[Diet | None] = mapped_column(enum_type(Diet, "extra_diet"))


class ChatAllergen(Base):
    """An allergy said in this chat. It adds to the ones in the profile."""

    __tablename__ = "chat_allergens"

    chat_id: Mapped[UUID] = mapped_column(
        ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True
    )
    allergen: Mapped[Allergen] = mapped_column(enum_type(Allergen, "allergen"), primary_key=True)


class ChatMessage(Base):
    """What the user said, and everything Genie did in reply."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        UniqueConstraint("chat_id", "position"),
        CheckConstraint("position > 0", name="position_positive"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    chat_id: Mapped[UUID] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"))
    position: Mapped[int]
    text: Mapped[str]
    input_type: Mapped[InputType] = mapped_column(enum_type(InputType, "input_type"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # The rest is filled when the reply ends.
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # for the screen
    model_messages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    model_name: Mapped[str | None]
    input_tokens: Mapped[int | None]
    cached_tokens: Mapped[int | None]  # part of input_tokens, and much cheaper
    output_tokens: Mapped[int | None]
    tool_calls: Mapped[int | None]
    duration_ms: Mapped[int | None]


class ChatBill(Base):
    """A bill shown in a chat. Genie can only order what an earlier message showed."""

    __tablename__ = "chat_bills"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)  # in the order shown
    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), index=True
    )
    confirmation_id: Mapped[UUID] = mapped_column(
        ForeignKey("order_previews.id", ondelete="CASCADE"), unique=True
    )
