import asyncio
import logging
import time
from collections.abc import AsyncIterator, Sequence, Set
from contextlib import suppress
from datetime import timedelta
from typing import Any
from uuid import UUID

from pydantic_ai.exceptions import RunCancelled, UserError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ThinkingPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.usage import RunUsage, UsageLimits
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.cart.service import get_carts
from app.catalog.service import find_restaurant, get_dishes
from app.core import clock, db
from app.core.errors import ConflictError, NotFoundError, TooManyRequestsError
from app.genie import llm, speech
from app.genie.agent import agent, connect_tools, dish_ids_in
from app.genie.guard import ChatRules, find_unsafe
from app.genie.history import dump_messages, finish_messages, load_messages
from app.genie.models import Chat, ChatBill, ChatMessage, InputType
from app.genie.prompt import describe_message, describe_user
from app.genie.rules import load_rules, remove_rules
from app.genie.schemas import (
    ChatMessageOutput,
    ChatOutput,
    ChatRulesOutput,
    DoneEvent,
    ErrorItem,
    MessageInput,
    OrderItem,
    StoppedItem,
    TextItem,
    ThinkingEvent,
)
from app.genie.turn import Turn
from app.orders import service as orders
from app.orders.schemas import OrderOutput
from app.profile.service import get_customer, get_profile
from app.safety.types import Allergen, Diet

logger = logging.getLogger(__name__)

MAX_MODEL_REQUESTS = 20  # a last resort: MAX_TOOL_CALLS ends most loops with a proper answer
REPLY_SECONDS = 150
# Longer than any reply, so that it only runs out if the app crashed.
REPLY_LEASE = timedelta(seconds=REPLY_SECONDS + 60)
# How far back the model can see: it grows to the most, then is cut back to the fewest. 30 messages
# of a heavy chat are about 90,000 tokens, and Sarvam 105B can take 128,000 with the new reply.
MOST_HISTORY = 30
FEWEST_HISTORY = 20
# The model's rate limit is shared by everyone, so one user can't use it all up.
MAX_MESSAGES_PER_MINUTE = 8

NO_ANSWER = "Genie couldn't answer just now. Your carts and orders are safe. Please try again."
BUSY = (
    "Lots of people are ordering right now, so Genie couldn't answer. Your carts and orders are "
    "safe. Please try again in a minute."
)
TOO_SLOW = "That took too long, so Genie stopped. Please try again."

_running: set[asyncio.Task[None]] = set()  # asyncio itself doesn't keep tasks alive


async def get_current_chat(session: AsyncSession, user_id: UUID) -> ChatOutput | None:
    chat = await session.scalar(
        select(Chat).where(Chat.user_id == user_id).order_by(Chat.created_at.desc()).limit(1)
    )
    return await _to_output(session, chat) if chat else None


async def start_chat(session: AsyncSession, user_id: UUID) -> ChatOutput:
    chat = Chat(user_id=user_id, created_at=clock.now())
    session.add(chat)
    await session.commit()
    return await _to_output(session, chat)


async def speak_reply(session: AsyncSession, user_id: UUID, chat_id: UUID) -> bytes:
    """Read the latest reply aloud. The words come from the saved chat, never from the request, so
    nobody can use this to speak something else."""
    chat = await _find_chat(session, user_id, chat_id)
    message = await session.scalar(
        select(ChatMessage)
        .where(ChatMessage.chat_id == chat.id)
        .order_by(ChatMessage.position.desc())
        .limit(1)
    )
    if message is None or message.input_type not in (InputType.TAP, InputType.HANDS_FREE):
        raise NotFoundError("There is nothing to say")
    text, language = speech.write_speech(
        message.text, message.items, hands_free=message.input_type == InputType.HANDS_FREE
    )
    if not text:
        raise NotFoundError("There is nothing to say")
    await session.commit()  # free the database while Sarvam works
    return await speech.speak(user_id, text, language)


async def forget_rules(
    session: AsyncSession, user_id: UUID, chat_id: UUID, allergens: Set[Allergen], diet: Diet | None
) -> ChatRulesOutput:
    chat = await _find_chat(session, user_id, chat_id)
    await remove_rules(session, chat_id, allergens, diet)
    await session.refresh(chat)
    return _rules_output(await load_rules(session, chat))


async def place_order(
    session: AsyncSession, user_id: UUID, chat_id: UUID, confirmation_id: UUID
) -> OrderOutput:
    """Order a bill from this chat, because the user pressed its button. No model is involved."""
    chat = await _find_chat(session, user_id, chat_id)
    shown = await session.scalar(
        select(ChatBill.id)
        .join(ChatMessage, ChatMessage.id == ChatBill.message_id)
        .where(ChatMessage.chat_id == chat_id, ChatBill.confirmation_id == confirmation_id)
    )
    bill = (await orders.get_bill_facts(session, user_id, {confirmation_id})).get(confirmation_id)
    if shown is None or bill is None:
        raise NotFoundError("This bill isn't from this chat")
    dishes = await get_dishes(session, bill.quantities.keys())
    if unsafe := find_unsafe(await load_rules(session, chat), dishes.values()):
        reasons = ". ".join(f"{dishes[dish_id].name}: {why}" for dish_id, why in unsafe.items())
        raise ConflictError(f"This isn't safe with what you said in this chat. {reasons}")

    order = await orders.place_order(session, user_id, confirmation_id, by_hand=True)
    said = f"The order from {order.restaurant} is placed, for ₹{order.bill.total:g}."
    await _add_message(
        session,
        chat_id,
        text="Place order",
        input_type=InputType.BUTTON,
        items=[
            OrderItem(
                order_id=order.id, restaurant=order.restaurant, total=order.bill.total
            ).model_dump(mode="json")
        ],
        model_messages=dump_messages(
            [
                ModelRequest([UserPromptPart("[From the app: I pressed Place order.]")]),
                ModelResponse([TextPart(said)]),
            ]
        ),
    )
    await session.commit()
    return order


async def start_reply(
    session: AsyncSession,
    user_id: UUID,
    token: str,
    mcp_app: Any,
    chat_id: UUID,
    data: MessageInput,
) -> Turn:
    """Save the user's message and start replying in the background. Turn.events has the reply.

    The reply doesn't depend on the request that asked for it, so a closed tab can't cut an order
    in half. The caller stops it if nobody is listening any more.
    """
    model = llm.build_model()
    chat = await _find_chat(session, user_id, chat_id)
    await _check_pace(session, user_id)
    claimed = await session.scalar(
        update(Chat)
        .where(
            Chat.id == chat_id,
            or_(Chat.replying_until.is_(None), Chat.replying_until < clock.now()),
        )
        .values(replying_until=clock.now() + REPLY_LEASE)
        .returning(Chat.id)
    )
    if claimed is None:
        raise ConflictError("Genie is still replying. Wait for it, or stop it first")

    earlier = await _load_history(session, chat_id)
    message = await _add_message(session, chat_id, text=data.text, input_type=data.input_type)
    profile = await get_profile(session, user_id)
    customer = await get_customer(session, user_id)
    rules = await load_rules(session, chat)
    carts = await get_carts(session, user_id)
    turn = Turn(
        user_id=user_id,
        chat_id=chat_id,
        message_id=message.id,
        position=message.position,
        text=data.text,
        input_type=data.input_type,
        profile=profile,
        rules=rules,
        seen_dishes=dish_ids_in([row.model_messages for row in earlier])
        | {item.dish_id for cart in carts for item in cart.items},
        about_user=describe_user(
            profile, customer.budget_paise, rules, _removed_rules(earlier, rules)
        ),
    )
    prompt = describe_message(
        data.text,
        data.page,
        await _name_restaurant(session, data.restaurant_id),
        data.input_type,
        carts,
    )
    history = load_messages([part for row in earlier for part in row.model_messages])
    await session.commit()

    task = asyncio.create_task(_reply(turn, model, mcp_app, token, prompt, history))
    _running.add(task)
    task.add_done_callback(_running.discard)
    return turn


def stop_reply(turn: Turn) -> None:
    """Stop a reply that nobody is listening to. Harmless if it has already ended."""
    task = asyncio.create_task(turn.stop())
    _running.add(task)
    task.add_done_callback(_running.discard)


async def _reply(
    turn: Turn,
    model: Model,
    mcp_app: Any,
    token: str,
    prompt: str,
    history: Sequence[ModelMessage],
) -> None:
    started = time.monotonic()
    messages: list[ModelMessage] = [ModelRequest([UserPromptPart(prompt)])]
    usage = RunUsage()
    timed_out = False

    async def stop_when_too_slow() -> None:
        nonlocal timed_out
        await asyncio.sleep(REPLY_SECONDS)
        timed_out = True
        await turn.stop()

    timer = asyncio.create_task(stop_when_too_slow())
    tools, http = connect_tools(mcp_app, token)
    try:
        async with (
            http,
            agent.run_stream_events(
                prompt,
                model=model,
                message_history=history,
                deps=turn,
                toolsets=[tools],
                usage_limits=UsageLimits(request_limit=MAX_MODEL_REQUESTS),
            ) as events,
        ):
            turn.cancel_run = events.cancel
            if turn.is_stopping:
                events.cancel()
            turn.send(ThinkingEvent())
            try:
                await _stream(turn, events)
            finally:
                turn.cancel_run = None
                with suppress(UserError):  # it failed before it began
                    messages, usage = events.new_messages(), events.usage
        if not turn.items:
            turn.send(ErrorItem(message=NO_ANSWER))
    except RunCancelled as stopped:
        messages, usage = stopped.new_messages() or messages, stopped.usage
        turn.send(ErrorItem(message=TOO_SLOW) if timed_out else StoppedItem())
    except Exception as error:
        logger.exception("Genie failed to reply")
        turn.send(ErrorItem(message=BUSY if llm.is_rate_limit(error) else NO_ANSWER))
    finally:
        timer.cancel()
        try:
            await _save_reply(turn, messages, usage, time.monotonic() - started)
        except Exception:
            logger.exception("Couldn't save Genie's reply")
        turn.send(DoneEvent())
        turn.end()


async def _stream(turn: Turn, events: AsyncIterator[Any]) -> None:
    """Pass on the model's words. Tools send their own events, from GuardedTools."""
    at_start = True  # of a piece of text. Some models begin with blank lines
    # Words about dishes without cards. Genie writes them again after showing the cards, so they are
    # only shown if nothing better comes.
    held = ""
    async for event in events:
        match event:
            case PartStartEvent(part=ThinkingPart()):
                turn.send(ThinkingEvent())
                continue
            case PartStartEvent(part=TextPart(content=words)):
                at_start, held = True, ""
            case PartStartEvent(part=ToolCallPart(tool_name="ask_user")) if held:
                turn.send(TextItem(text=held))  # a question ends the reply, so nothing else comes
                held = ""
                continue
            case PartDeltaEvent(delta=TextPartDelta(content_delta=words)):
                pass
            case _:
                continue
        if at_start:
            words = words.lstrip()
        if words:
            at_start = False
            if turn.must_show_dishes:
                held += words
            else:
                turn.send(TextItem(text=words))
    if held:  # nothing better came
        turn.send(TextItem(text=held))


async def _save_reply(
    turn: Turn, messages: Sequence[ModelMessage], usage: RunUsage, seconds: float
) -> None:
    """Save the reply, and let the user send another message."""
    names = [message.model_name for message in messages if isinstance(message, ModelResponse)]
    async with db.SessionLocal() as session:
        await session.execute(
            update(ChatMessage)
            .where(ChatMessage.id == turn.message_id)
            .values(
                items=[item.model_dump(mode="json") for item in turn.items],
                model_messages=dump_messages(finish_messages(messages, turn.results)),
                model_name=next((name for name in reversed(names) if name), None),
                input_tokens=usage.input_tokens,
                cached_tokens=usage.cache_read_tokens,
                output_tokens=usage.output_tokens,
                tool_calls=turn.tool_calls,
                duration_ms=round(seconds * 1000),
            )
        )
        await session.execute(
            update(Chat).where(Chat.id == turn.chat_id).values(replying_until=None)
        )
        await session.commit()


async def _find_chat(session: AsyncSession, user_id: UUID, chat_id: UUID) -> Chat:
    chat = await session.scalar(select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id))
    if chat is None:
        raise NotFoundError("Chat not found")
    return chat


async def _check_pace(session: AsyncSession, user_id: UUID) -> None:
    sent = await session.scalar(
        select(func.count())
        .select_from(ChatMessage)
        .join(Chat, Chat.id == ChatMessage.chat_id)
        .where(
            Chat.user_id == user_id,
            ChatMessage.created_at > clock.now() - timedelta(minutes=1),
            ChatMessage.input_type != InputType.BUTTON,  # never reaches the model
        )
    )
    if sent >= MAX_MESSAGES_PER_MINUTE:
        raise TooManyRequestsError("You're sending messages too quickly. Try again in a minute")


async def _load_history(session: AsyncSession, chat_id: UUID) -> Sequence[ChatMessage]:
    """The latest messages, oldest first.

    Old ones are dropped in batches, not one each time. A model's prompt cache only works while the
    start of the history stays the same, so between two cuts it only grows at the end.
    """
    count = await _last_position(session, chat_id)
    batch = MOST_HISTORY - FEWEST_HISTORY + 1
    dropped = max(0, count - FEWEST_HISTORY) // batch * batch
    messages = await session.scalars(
        select(ChatMessage)
        .where(ChatMessage.chat_id == chat_id, ChatMessage.position > dropped)
        .order_by(ChatMessage.position)
    )
    return messages.all()


async def _last_position(session: AsyncSession, chat_id: UUID) -> int:
    """Also how many messages the chat has, because positions start at 1 and none is deleted."""
    last = await session.scalar(
        select(func.max(ChatMessage.position)).where(ChatMessage.chat_id == chat_id)
    )
    return last or 0


async def _add_message(session: AsyncSession, chat_id: UUID, **values: Any) -> ChatMessage:
    # Two messages at once would get the same position, so the second waits here.
    await session.execute(select(Chat.id).where(Chat.id == chat_id).with_for_update())
    position = await _last_position(session, chat_id) + 1
    message = ChatMessage(chat_id=chat_id, position=position, created_at=clock.now(), **values)
    session.add(message)
    await session.flush()
    return message


def _removed_rules(earlier: Sequence[ChatMessage], rules: ChatRules) -> list[str]:
    """Rules this chat had once, and the user has removed."""
    noted = [item for row in earlier for item in row.items if item["type"] == "rule"]
    allergens = {label for item in noted for label in item["allergens"]} - rules.allergens
    diets = {item["diet"] for item in noted if item["diet"]} if rules.diet is None else set()
    return sorted(allergens) + sorted(diets)


async def _name_restaurant(session: AsyncSession, restaurant_id: str | None) -> str | None:
    restaurant = await find_restaurant(session, restaurant_id) if restaurant_id else None
    if restaurant is None:
        return None
    return f"{restaurant.name} (restaurant_id {restaurant.id})"


async def _to_output(session: AsyncSession, chat: Chat) -> ChatOutput:
    messages = await session.scalars(
        select(ChatMessage).where(ChatMessage.chat_id == chat.id).order_by(ChatMessage.position)
    )
    return ChatOutput(
        id=chat.id,
        is_replying=chat.replying_until is not None and chat.replying_until > clock.now(),
        rules=_rules_output(await load_rules(session, chat)),
        messages=[
            ChatMessageOutput(
                id=row.id,
                text=row.text,
                input_type=row.input_type,
                created_at=row.created_at,
                items=row.items,
            )
            for row in messages
        ],
    )


def _rules_output(rules: ChatRules) -> ChatRulesOutput:
    return ChatRulesOutput(allergens=sorted(rules.allergens), diet=rules.diet)
