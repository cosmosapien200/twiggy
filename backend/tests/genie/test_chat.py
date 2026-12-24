"""Streaming, saved chats, limits, and what happens when something goes wrong."""

import asyncio
import json
from uuid import UUID

import pytest
from pydantic_ai.exceptions import ModelHTTPError, ModelRateLimitError
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from sqlalchemy import select

from app.core.config import settings
from app.genie import llm, service
from app.genie.history import dump_messages
from app.genie.models import ChatMessage, InputType
from app.main import api
from tests.genie.conftest import BILL, add, place_last_bill
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fake_clock", "fees")

SEARCH = ("search_restaurants", {"dish": "Dish"})
OPTIONS = ("show_options", {"dish_ids": ["d1", "d2"]})


@pytest.fixture
async def menu(session):
    dishes = [make_dish("d1"), make_dish("d2"), make_dish("nutty", contains=("peanut",))]
    await save(session, make_restaurant(dishes=dishes))


@pytest.fixture
async def chat(open_chat, menu):
    return await open_chat()


def of_type(events, kind: str) -> list[dict]:
    return [event for event in events if event["type"] == kind]


async def test_the_reply_streams_and_is_saved(chat):
    events = await chat.say("find a dish", [SEARCH], [OPTIONS], "\n\nI found some")
    assert events[0] == {"type": "thinking", "busy": False}
    assert events[-1] == {"type": "done"}
    running, done, *_ = of_type(events, "tool")
    assert running["id"] == done["id"]
    assert (running["label"], done["label"]) == ("Searching for Dish", "Found 3 dishes")
    assert len(of_type(events, "text")) > 1

    saved = await chat.saved()
    assert saved["is_replying"] is False
    [message] = saved["messages"]
    assert [item["type"] for item in message["items"]] == ["tool", "tool", "options", "text"]
    assert message["items"][-1]["text"] == "I found some "


async def test_the_next_message_remembers_the_last(chat, session):
    await chat.say("find a dish", [SEARCH], [OPTIONS], "I found some")
    await chat.say("the first", "Sure")
    messages, _ = chat.model.requests[-1]
    assert "find a dish" in str(messages)
    assert "Dish d1" in str(messages)
    row = (await session.scalars(select(ChatMessage).order_by(ChatMessage.position))).first()
    assert (row.model_name, row.tool_calls) == ("fake", 2)
    assert "You are Genie" not in str(row.model_messages)


async def test_cards_only_show_dishes_from_this_chat(chat):
    await chat.say("show me", [OPTIONS], "Hmm")
    assert "Search first" in await chat.refusal()

    events = await chat.say("search then", [SEARCH], [OPTIONS], "Which one?")
    [card] = of_type(events, "options")
    assert [option["dish"]["name"] for option in card["options"]] == ["Dish d1", "Dish d2"]
    events = await chat.say("again", [OPTIONS], "Which one?")
    assert len(of_type(events, "options")) == 1


async def test_cards_never_show_unsafe_dishes(open_chat, menu):
    chat = await open_chat(allergens=["peanut"])
    show = ("show_options", {"dish_ids": ["nutty"]})
    await chat.say("nutty", [("get_menu", {"restaurant_id": "r1"})], [show], "Sorry", "Sorry")
    refusals = [part for part in tool_returns(chat) if part.outcome == "failed"]
    assert "isn't safe" in refusals[0].content


def tool_returns(chat) -> list[ToolReturnPart]:
    messages, _ = chat.model.requests[-1]
    return [part for m in messages for part in m.parts if isinstance(part, ToolReturnPart)]


def words_in(events) -> str:
    return "".join(event["text"] for event in of_type(events, "text")).strip()


@pytest.mark.parametrize(
    "find",
    [SEARCH, ("search_restaurants", {"query": "lunch"}), ("get_menu", {"restaurant_id": "r1"})],
)
async def test_dishes_are_never_offered_in_words_alone(chat, find):
    events = await chat.say("lunch", [find], "Try d1 or d2", [OPTIONS], "Which one?")
    assert len(of_type(events, "options")) == 1
    assert words_in(events) == "Which one?"  # the reply without cards was never shown
    [message] = (await chat.saved())["messages"]
    assert words_in(message["items"]) == "Which one?"


@pytest.mark.parametrize(
    "spice, state", [("0", "done"), ("null", "done"), ("5", "done"), ("hot", "failed")]
)
async def test_numbers_sent_as_text_do_not_break_the_reply(chat, spice, state):
    search = ("search_restaurants", {"min_spice": spice, "limit": "5", "veg_only": "false"})
    events = await chat.say("spicy", [search], "Here", "Here")
    assert of_type(events, "tool")[1]["state"] == state
    assert of_type(events, "error") == []


async def test_genie_may_decide_that_nothing_is_worth_a_card(chat):
    events = await chat.say("sushi", [SEARCH], "None of these is sushi", "Sorry, no sushi here")
    assert words_in(events) == "Sorry, no sushi here"
    assert len(chat.model.requests) == 3  # it is only asked once


async def test_a_bill_or_question_needs_no_cards(chat):
    await chat.say("d1", [SEARCH], [add()], [BILL], "Shall I order it?")
    assert len(chat.model.requests) == 4
    ask = ("ask_user", {"question": "Which size?", "answers": ["Small", "Large"]})
    await chat.say("another", [SEARCH], [ask])
    assert len(chat.model.requests) == 6


async def test_other_dishes_are_not_called_no_match(chat):
    events = await chat.say("lunch", [("search_restaurants", {"query": "lunch"})], [OPTIONS], "Hm")
    assert of_type(events, "tool")[1]["label"] == "No exact match, but found 3 more to try"


async def test_a_question_can_be_the_whole_reply(chat):
    ask = ("ask_user", {"question": "Veg or not?", "answers": ["Veg", "Anything"]})
    events = await chat.say("something nice", [ask])
    assert len(chat.model.requests) == 1  # asking ends the reply
    [question] = of_type(events, "question")
    assert question["answers"] == ["Veg", "Anything"]
    assert of_type(events, "error") == []
    await chat.say("Veg", "Here you go")


async def test_at_most_15_tools_a_message(chat):
    view = ("view_cart", {})
    events = await chat.say("loop", *[[view]] * 16, "Here is what I have so far")
    assert "used all your tool calls" in await chat.refusal()
    assert len(of_type(events, "tool")) == 30  # each starts and ends
    assert of_type(events, "error") == []


async def test_a_model_that_never_stops_is_stopped(chat):
    events = await chat.say("loop", *[[("view_cart", {})]] * 30)
    assert of_type(events, "error")
    assert len(chat.model.requests) == service.MAX_MODEL_REQUESTS


async def test_tools_called_together_run_in_order(chat):
    events = await chat.say("two of d1", [add(), add("d2"), BILL], "₹420. Order?")
    [bill] = of_type(events, "bill")
    assert bill["bill"]["bill"]["total"] == 420


async def test_a_failing_model_leaves_a_working_chat(chat, session):
    async def fail(*_):
        raise ModelHTTPError(503, "fake", "secret details")

    events = await chat.say("hi", [add()], lambda messages: fail())
    [error] = of_type(events, "error")
    assert "secret" not in error["message"]
    assert events[-1] == {"type": "done"}

    await chat.say("again", "Hello!")
    messages, _ = chat.model.requests[-1]
    assert "Dish d1" in str(messages)  # it still knows what it added
    assert len(await chat.orders()) == 0


async def test_the_fallback_answers_when_the_main_model_is_down(chat, monkeypatch):
    async def down(messages, info):
        raise ModelHTTPError(429, "main")
        yield ""

    main = FunctionModel(stream_function=down, model_name="main")
    backup = FunctionModel(stream_function=chat.model.stream, model_name="backup")
    monkeypatch.setattr(llm, "build_model", lambda: FallbackModel(main, backup))
    events = await chat.say("d1", [add()], "Added")
    assert of_type(events, "error") == []


async def test_the_fallback_never_repeats_half_an_answer(chat, monkeypatch):
    async def breaks(messages, info):
        yield "I will "
        raise ModelHTTPError(503, "main")

    main = FunctionModel(stream_function=breaks, model_name="main")
    backup = FunctionModel(stream_function=chat.model.stream, model_name="backup")
    monkeypatch.setattr(llm, "build_model", lambda: FallbackModel(main, backup))
    events = await chat.say("d1", [add()], "Added")
    assert len(of_type(events, "error")) == 1
    assert chat.model.requests == []


async def test_without_a_model_genie_says_so(client, mcp_app, monkeypatch):
    monkeypatch.setattr(settings, "genie_model_name", None)
    llm.build_model.cache_clear()
    user = await new_user(client)
    chat_id = (await client.post("/api/genie/chats", headers=user)).json()["id"]
    response = await client.post(
        f"/api/genie/chats/{chat_id}/messages", json={"text": "hi"}, headers=user
    )
    assert response.status_code == 503


class Paused:
    """A step that waits, so a test can do something in the middle of a reply."""

    def __init__(self, step) -> None:
        self.reached, self.go_on, self.step = asyncio.Event(), asyncio.Event(), step

    async def _wait(self):
        self.reached.set()
        await self.go_on.wait()
        return self.step

    def __call__(self, messages):
        return self._wait()


async def test_one_reply_at_a_time(chat):
    pause = Paused("Done")
    first = asyncio.create_task(chat.say("first", pause))
    await pause.reached.wait()
    second = await chat.send("second")
    assert second.status_code == 409
    assert (await chat.saved())["is_replying"] is True
    pause.go_on.set()
    await first
    await chat.say("third", "Hi")


async def test_a_crashed_reply_does_not_block_the_chat_forever(chat, fake_clock):
    pause = Paused("Done")
    first = asyncio.create_task(chat.say("first", pause))
    await pause.reached.wait()
    fake_clock.advance(minutes=5)
    assert (await chat.saved())["is_replying"] is False
    pause.go_on.set()
    await first


async def start(chat, session, text: str, *steps):
    """Reply without a web request, to stop it like a closed tab does."""
    chat.model.steps = list(steps)
    user = (await chat.client.get("/api/auth/me", headers=chat.user)).json()
    return await service.start_reply(
        session,
        UUID(user["id"]),
        chat.user["Authorization"].removeprefix("Bearer "),
        api.state.mcp_app,
        UUID(chat.id),
        service.MessageInput(text=text),
    )


async def test_stopping_keeps_what_was_done(chat, session):
    pause = Paused([BILL])
    turn = await start(chat, session, "d1", [add()], pause)
    await pause.reached.wait()
    service.stop_reply(turn)
    events = [event.type async for event in turn.events()]
    assert events[-2:] == ["stopped", "done"]

    [message] = (await chat.saved())["messages"]
    assert [item["type"] for item in message["items"]] == ["tool", "stopped"]
    assert len((await chat.client.get("/api/carts", headers=chat.user)).json()) == 1
    await chat.say("what did you add?", "Dish d1")
    assert "Dish d1" in str(chat.model.requests[-1][0])


async def test_stopping_never_cuts_an_order_in_half(chat, session, monkeypatch):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    original = service.orders.place_order
    placing, go_on = asyncio.Event(), asyncio.Event()

    async def slow(*args, **options):
        placing.set()
        await go_on.wait()
        return await original(*args, **options)

    monkeypatch.setattr("app.orders.service.place_order", slow)
    turn = await start(chat, session, "yes", place_last_bill, "Done")
    await placing.wait()
    service.stop_reply(turn)
    await asyncio.sleep(0.05)
    go_on.set()
    events = [event.type async for event in turn.events()]
    assert "order" in events
    [order] = await chat.orders()

    messages = (await chat.saved())["messages"]
    assert messages[-1]["items"][1]["order_id"] == order["id"]
    await chat.say("did you order it?", "Yes")
    [result] = [
        part.content
        for message in chat.model.requests[-1][0]
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_name == "place_order"
    ]
    assert result["order_id"] == order["id"]


async def test_stopping_skips_the_tools_still_waiting(chat, session):
    pause = Paused([add(), add("d2")])
    turn = await start(chat, session, "both", pause)
    await pause.reached.wait()
    await turn.tool_lock.acquire()  # as if a tool were running
    pause.go_on.set()
    await asyncio.sleep(0.05)
    service.stop_reply(turn)
    await asyncio.sleep(0)
    turn.tool_lock.release()
    _ = [event async for event in turn.events()]
    assert (await chat.client.get("/api/carts", headers=chat.user)).json() == []
    await chat.say("hello?", "Hi")
    calls = {
        part.tool_call_id
        for message in chat.model.requests[-1][0]
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart)
    }
    returns = {
        part.tool_call_id
        for message in chat.model.requests[-1][0]
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    }
    assert calls == returns  # models refuse a history where these don't match


async def test_a_slow_reply_ends(chat, session, monkeypatch):
    monkeypatch.setattr(service, "REPLY_SECONDS", 0.05)
    turn = await start(chat, session, "hi", Paused("Never"))
    events = [event async for event in turn.events()]
    assert events[-2].message == service.TOO_SLOW


async def test_cards_leave_out_lookalikes(chat, session):
    """Two dishes with the same name from one restaurant would look like a mistake."""
    twins = [
        make_dish("t1", name="Rice", price_paise=34100),
        make_dish("t2", name="Rice", price_paise=27200),
    ]
    await save(session, make_restaurant("r2", dishes=[*twins, make_dish("t3")]))
    show = ("show_options", {"dish_ids": ["t1", "t2", "t3"]})
    events = await chat.say("rice", [("get_menu", {"restaurant_id": "r2"})], [show], "Which one?")
    [card] = of_type(events, "options")
    assert [option["dish"]["dish_id"] for option in card["options"]] == ["t2", "t3"]


async def test_a_cheaper_dish_with_the_same_name_comes_first(chat, session):
    """A search lists only some dishes of a restaurant, so the model could miss the cheaper one."""
    dishes = [
        make_dish("t1", name="Rice", price_paise=34100),
        make_dish("t2", name="Rice", price_paise=27200),
        make_dish("t3", name="Rice", price_paise=30000),
        make_dish("t4", name="Rice", price_paise=10000, is_available=False),
    ]
    await save(session, make_restaurant("r2", dishes=dishes))
    see = ("get_menu", {"restaurant_id": "r2"})
    show = ("show_options", {"dish_ids": ["t1"]})
    events = await chat.say("rice", [see], [show], "This one?")
    assert of_type(events, "options")[0]["options"][0]["dish"]["dish_id"] == "t2"

    await chat.say("add it", [add("t1")], "Done")
    added = tool_returns(chat)[-1].content
    assert [item["dish_id"] for item in added["items"]] == ["t2"]
    assert "cheaper one was added" in added["note"]

    # One that the user added from the menu page isn't swapped.
    item = {"dish_id": "t3", "quantity": 1}
    await chat.client.post("/api/carts/items", json=item, headers=chat.user)
    await chat.say("one more of the ₹300 one", [add("t3")], "Done")
    items = tool_returns(chat)[-1].content["items"]
    assert {item["dish_id"]: item["quantity"] for item in items} == {"t2": 1, "t3": 2}


async def test_words_before_the_cards_are_not_repeated(chat):
    """Some models write their answer, call the tool, and then write it again."""

    async def answer_twice(messages, info):
        yield "Try one of these "
        yield {0: DeltaToolCall(name="show_options", json_args=json.dumps(OPTIONS[1]))}

    chat.model.raw = answer_twice
    events = await chat.say("find", [SEARCH], "raw", "Try one of these")
    assert words_in(events) == "Try one of these"


async def test_equal_dishes_get_one_card(chat, session):
    """The contest's data sells some dishes twice, with the same name and price."""
    dishes = [make_dish(id_, name="Rice") for id_ in ("t1", "t2")]
    await save(session, make_restaurant("r2", dishes=[*dishes, make_dish("t3", name="Dal")]))
    see = ("get_menu", {"restaurant_id": "r2"})
    show = ("show_options", {"dish_ids": ["t2", "t3", "t1"]})
    events = await chat.say("rice", [see], [show], "These?")
    [cards] = of_type(events, "options")
    assert [card["dish"]["name"] for card in cards["options"]] == ["Rice", "Dal"]


def limited_model(refusals: int, model: FunctionModel) -> tuple[llm.PatientModel, list[int]]:
    """Says "too many requests" this many times, then answers."""
    tries: list[int] = []

    async def answer(messages, info):
        tries.append(1)
        if len(tries) <= refusals:
            raise ModelRateLimitError("main", "Too many requests")
        async for part in model.stream_function(messages, info):
            yield part

    return llm.PatientModel(FunctionModel(stream_function=answer, model_name="main")), tries


@pytest.fixture
def waits(monkeypatch) -> list[float]:
    """How long each wait would have been, without waiting."""
    seconds: list[float] = []
    sleep = asyncio.sleep

    async def record(delay: float) -> None:
        if delay > llm.MAX_WAIT_SECONDS:  # the timer that ends slow replies
            return await sleep(delay)
        seconds.append(delay)
        await sleep(0)

    monkeypatch.setattr(llm.asyncio, "sleep", record)
    return seconds


async def test_a_rate_limit_is_waited_out(chat, monkeypatch, waits):
    model, tries = limited_model(2, FunctionModel(stream_function=chat.model.stream))
    monkeypatch.setattr(llm, "build_model", lambda: model)
    events = await chat.say("d1", [add()], "Added")
    assert of_type(events, "error") == []
    assert [event["busy"] for event in of_type(events, "thinking")].count(True) == 2
    assert len(tries) == 4  # two refusals, then the two steps
    first, second = waits
    assert first < 1.3 < second


async def test_the_fallback_takes_over_from_a_long_rate_limit(chat, monkeypatch, waits):
    main, _ = limited_model(1000, FunctionModel(stream_function=chat.model.stream))
    backup = FunctionModel(stream_function=chat.model.stream, model_name="backup")
    monkeypatch.setattr(llm, "build_model", lambda: FallbackModel(main, backup))
    events = await chat.say("d1", [add()], "Added")
    assert of_type(events, "error") == []
    assert 10 < sum(waits) <= llm.MAX_WAIT_SECONDS  # in the whole reply, not for each step


async def test_genie_says_so_when_every_model_is_busy(chat, monkeypatch, waits):
    main, _ = limited_model(1000, FunctionModel(stream_function=chat.model.stream))
    backup, _ = limited_model(1000, FunctionModel(stream_function=chat.model.stream))
    monkeypatch.setattr(llm, "build_model", lambda: FallbackModel(main, backup.wrapped))
    [error] = of_type(await chat.say("hi", "Hello"), "error")
    assert error["message"] == service.BUSY


async def test_one_user_cannot_use_up_the_rate_limit(chat, open_chat, fake_clock):
    for _ in range(service.MAX_MESSAGES_PER_MINUTE):
        await chat.say("hi", "Hello")
    refused = await chat.send("hi")
    assert refused.status_code == 429
    assert "too quickly" in refused.json()["detail"]

    another = (await chat.client.post("/api/genie/chats", headers=chat.user)).json()["id"]
    first, chat.id = chat.id, another
    assert (await chat.send("hi")).status_code == 429  # a new chat doesn't help

    chat.id = first
    friend = await open_chat()
    await friend.say("hi", "Hello")
    fake_clock.advance(minutes=1, seconds=1)
    await chat.say("hi", "Hello")


@pytest.mark.parametrize("quantity", [{}, {"quantity": None}])
async def test_genie_never_guesses_how_many(chat, quantity):
    step = [("add_to_cart", {"dish_id": "d1", **quantity})]
    await chat.say("order 16 d1", step, "Do you want 16 portions?")
    assert "you didn't say how many" in await chat.refusal()
    assert (await chat.client.get("/api/carts", headers=chat.user)).json() == []

    _, info = chat.model.requests[-1]
    [tool] = [tool for tool in info.function_tools if tool.name == "add_to_cart"]
    assert tool.parameters_json_schema["required"] == ["dish_id", "quantity"]


async def add_messages(session, chat, first: int, last: int) -> None:
    """Messages that were sent earlier. The text of each one is its position."""
    for position in range(first, last + 1):
        talk = [ModelRequest([UserPromptPart(f"{position}")]), ModelResponse([TextPart("Sure")])]
        message = ChatMessage(
            chat_id=UUID(chat.id),
            position=position,
            text=f"{position}",
            input_type=InputType.BUTTON,  # so that they don't count as sent in the last minute
            model_messages=dump_messages(talk),
        )
        session.add(message)
    await session.commit()


async def seen_history(chat) -> list[int]:
    """The positions of the earlier messages that the model gets with a new one."""
    await chat.say("new", "Sure")
    messages, _ = chat.model.requests[-1]
    prompts = [p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart)]
    assert prompts[-1].endswith("new")
    return [int(prompt) for prompt in prompts[:-1]]


@pytest.mark.parametrize(
    ("saved", "first_seen"),
    [
        (0, 1),
        (1, 1),
        (20, 1),
        (29, 1),
        (30, 1),  # as long as it gets
        (31, 12),  # cut to the newest 20
        (32, 12),
        (40, 12),
        (41, 12),
        (42, 23),  # cut again
        (43, 23),
    ],
)
async def test_old_messages_are_dropped_in_batches(chat, session, saved, first_seen):
    await add_messages(session, chat, 1, saved)
    assert await seen_history(chat) == list(range(first_seen, saved + 1))
    assert len((await chat.saved())["messages"]) == saved + 1  # nothing is deleted


async def test_the_history_only_grows_at_the_end_between_cuts(chat, session, fake_clock):
    """Compares what the model gets, message by message, because that is what it caches."""
    await add_messages(session, chat, 1, 28)
    sent = []
    for _ in range(16):  # with 28 to 43 earlier messages
        await chat.say("more", "Sure")
        messages, _ = chat.model.requests[-1]
        sent.append([part.content for message in messages for part in message.parts])
        fake_clock.advance(minutes=1)
    grew = [new[: len(old)] == old for old, new in zip(sent, sent[1:], strict=False)]
    cuts = [28 + index for index, same in enumerate(grew, 1) if not same]
    assert cuts == [31, 42]
