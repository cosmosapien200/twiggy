"""Remembers the allergies and diets said in a chat."""

from collections.abc import Set
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.genie.guard import ChatRules
from app.genie.models import Chat, ChatAllergen
from app.genie.schemas import RuleItem
from app.genie.turn import Turn
from app.safety.rules import stricter_diet
from app.safety.types import Allergen, Diet


async def load_rules(session: AsyncSession, chat: Chat) -> ChatRules:
    allergens = await session.scalars(
        select(ChatAllergen.allergen).where(ChatAllergen.chat_id == chat.id)
    )
    return ChatRules(allergens=frozenset(allergens), diet=chat.extra_diet)


async def add_rules(
    session: AsyncSession, turn: Turn, allergens: Set[Allergen], diet: Diet | None = None
) -> None:
    """Apply a new allergy or diet from now on, and show it. What already applies is ignored."""
    new = frozenset(allergens) - turn.rules.allergens - set(turn.profile.allergens)
    current = stricter_diet(turn.profile.diet, turn.rules.diet or turn.profile.diet)
    new_diet = diet if diet and stricter_diet(diet, current) != current else None
    if not new and new_diet is None:
        return
    session.add_all(ChatAllergen(chat_id=turn.chat_id, allergen=label) for label in new)
    if new_diet:
        await session.execute(
            update(Chat).where(Chat.id == turn.chat_id).values(extra_diet=new_diet)
        )
    await session.commit()
    turn.rules = ChatRules(turn.rules.allergens | new, new_diet or turn.rules.diet)
    turn.send(RuleItem(allergens=sorted(new), diet=new_diet))


async def remove_rules(
    session: AsyncSession, chat_id: UUID, allergens: Set[Allergen], diet: Diet | None
) -> None:
    """Forget exactly these, and leave the chat's other rules alone."""
    await session.execute(
        delete(ChatAllergen).where(
            ChatAllergen.chat_id == chat_id, ChatAllergen.allergen.in_(allergens)
        )
    )
    if diet:
        await session.execute(
            update(Chat).where(Chat.id == chat_id, Chat.extra_diet == diet).values(extra_diet=None)
        )
    await session.commit()
