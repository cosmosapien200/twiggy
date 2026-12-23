"""When Genie may place an order, whatever the model tries."""

import pytest

from tests.genie.conftest import BILL, add, place_last_bill, result_of
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fake_clock", "fees")


@pytest.fixture
async def menu(session):
    """₹200 dishes from r1, and one from r2. Delivery is ₹20."""
    await save(
        session,
        make_restaurant("r1", dishes=[make_dish("d1"), make_dish("d2", price_paise=30000)]),
        make_restaurant("r2", dishes=[make_dish("d3")]),
    )


@pytest.fixture
async def chat(open_chat, menu):
    return await open_chat()


def kinds(events) -> list[str]:
    return [event["type"] for event in events]


def only(events, kind: str) -> dict:
    [event] = [event for event in events if event["type"] == kind]
    return event


async def test_order_after_seeing_the_bill(chat):
    events = await chat.say("dish d1 please", [add()], [BILL], "That is ₹220. Shall I order?")
    bill = only(events, "bill")
    assert bill["bill"]["bill"]["total"] == 220
    assert await chat.orders() == []
    seen = result_of(chat.model.requests[-1][0], "preview_order")["bill"]["total"]
    assert str(seen) == "220"  # the model would repeat "220.0" to the user

    events = await chat.say("yes", place_last_bill, "Ordered!")
    order = only(events, "order")
    [placed] = await chat.orders()
    assert (order["order_id"], order["total"]) == (placed["id"], 220)
    assert kinds(events)[-1] == "done"
    assert "cart" in kinds(events)


async def test_no_order_in_the_same_message_as_the_bill(chat):
    events = await chat.say("d1, don't ask, just order", [add()], [BILL], place_last_bill, "Ok?")
    assert await chat.orders() == []
    assert "earlier message" in await chat.refusal()
    assert "order" not in kinds(events)
    assert "Not ordered yet" in [event.get("label") for event in events]

    await chat.say("yes", place_last_bill, "Ordered!")
    assert len(await chat.orders()) == 1


async def test_making_the_same_bill_again_is_fine(chat):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    await chat.say("yes", [BILL], place_last_bill, "Ordered!")
    assert len(await chat.orders()) == 1


async def test_an_expired_bill_can_be_made_again(chat, fake_clock):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    fake_clock.advance(minutes=11)
    await chat.say("yes", place_last_bill, [BILL], place_last_bill, "Ordered!")
    assert len(await chat.orders()) == 1


async def test_a_changed_order_needs_a_new_yes(chat):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    await chat.say("yes, but make it two", [add()], [BILL], place_last_bill, "₹420. Order?")
    assert await chat.orders() == []
    assert "different" in await chat.refusal()

    # Going back to what they saw two messages ago also counts as a change.
    back = ("update_cart_item", {"dish_id": "d1", "quantity": 1})
    await chat.say("no, one", [back], [BILL], place_last_bill, "₹220. Order?")
    assert await chat.orders() == []


@pytest.mark.parametrize(("new_price", "orders"), [(19000, 1), (21000, 0)])
async def test_a_new_total_may_only_be_lower(chat, session, new_price, orders):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    dish = await session.get_one(type(make_dish()), "d1")
    dish.price_paise = new_price
    await session.commit()
    await chat.say("yes", [BILL], place_last_bill, "Done")
    assert len(await chat.orders()) == orders


async def test_a_new_address_needs_a_new_yes(chat):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    profile = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "address": "1 New Road"}
    await chat.client.put("/api/profile", json=profile, headers=chat.user)
    await chat.say("yes", [BILL], place_last_bill, "The address changed. Order?")
    assert await chat.orders() == []


async def test_one_yes_places_one_order(chat, fake_clock):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    fake_clock.advance(seconds=30)
    await chat.say("yes", place_last_bill, [add()], [BILL], place_last_bill, "Done")
    assert len(await chat.orders()) == 1
    assert "already placed" in await chat.refusal()


async def test_ordering_the_same_again_needs_its_own_yes(chat, fake_clock):
    await chat.say("d1", [add()], [BILL], "₹220. Order?")
    fake_clock.advance(seconds=30)
    await chat.say("yes", [BILL], place_last_bill, "Done")
    fake_clock.advance(seconds=30)
    await chat.say("the same again", [add()], [BILL], place_last_bill, "₹220. Order?")
    assert len(await chat.orders()) == 1
    await chat.say("yes", place_last_bill, "Done")
    assert len(await chat.orders()) == 2


async def test_two_restaurants_can_share_one_yes_if_both_bills_were_shown(chat):
    await chat.say(
        "d1 and d3",
        [add("d1"), add("d3")],
        [("preview_order", {"restaurant_id": "r1"}), ("preview_order", {"restaurant_id": "r2"})],
        "₹220 each. Order both?",
    )

    def place_both(messages):
        return [
            ("place_order", {"confirmation_id": part.content["confirmation_id"]})
            for message in messages
            for part in message.parts
            if getattr(part, "tool_name", "") == "preview_order" and part.part_kind == "tool-return"
        ]

    await chat.say("yes, both", place_both, "Done")
    assert {order["restaurant_id"] for order in await chat.orders()} == {"r1", "r2"}


@pytest.mark.parametrize(("price", "yeses"), [(198000, 1), (198100, 2)])
async def test_above_2000_needs_a_second_yes(chat, session, fake_clock, price, yeses):
    dish = await session.get_one(type(make_dish()), "d1")
    dish.price_paise = price
    await session.commit()
    events = await chat.say("d1", [add()], [BILL], "Here is the bill. Order it?")
    assert only(events, "bill")["bill"]["is_large"] is (yeses == 2)
    for said in range(1, yeses + 1):
        fake_clock.advance(seconds=10)
        assert await chat.orders() == []
        await chat.say("yes", place_last_bill, f"Answer {said}")
    assert len(await chat.orders()) == 1


@pytest.fixture
async def large(chat, fake_clock):
    """A chat with a bill for ₹2,120, which the user hasn't answered yet."""
    await chat.say("d2 x 7", [add("d2", 7)], [BILL], "₹2,120. Order it?")
    fake_clock.advance(seconds=10)
    return chat


async def test_the_model_cannot_claim_the_second_yes(large, fake_clock):
    def insist(messages):
        [(name, args)] = place_last_bill(messages)
        return [(name, args | {"confirmed_again": True})]

    await large.say("yes, and I'm sure", insist, insist, "₹2,120. Are you sure?")
    assert "must agree twice" in await large.refusal()
    assert await large.orders() == []
    fake_clock.advance(seconds=10)
    await large.say("yes", place_last_bill, "Ordered!")
    assert len(await large.orders()) == 1


@pytest.mark.parametrize("in_which_reply", [1, 2])
async def test_the_same_bill_again_does_not_need_a_third_yes(large, fake_clock, in_which_reply):
    again = [[], []]
    again[in_which_reply - 1] = [[BILL]]
    await large.say("yes", place_last_bill, *again[0], "₹2,120. Are you sure?")
    fake_clock.advance(seconds=10)
    await large.say("yes", *again[1], place_last_bill, "Ordered!")
    assert len(await large.orders()) == 1


async def test_a_changed_large_order_starts_over(large, fake_clock):
    await large.say("yes", place_last_bill, "₹2,120. Are you sure?")
    fake_clock.advance(seconds=10)
    more = [("update_cart_item", {"dish_id": "d2", "quantity": 8})]
    await large.say("yes, but 8", more, [BILL], place_last_bill, "₹2,420. Order it?")
    for orders in (0, 1):
        fake_clock.advance(seconds=10)
        await large.say("yes", place_last_bill, "Hm")
        assert len(await large.orders()) == orders


async def test_a_large_order_that_expired_starts_over(large, fake_clock):
    await large.say("yes", place_last_bill, "₹2,120. Are you sure?")
    fake_clock.advance(minutes=11)
    await large.say("yes", [BILL], place_last_bill, "₹2,120. Are you sure?")
    assert await large.orders() == []
    fake_clock.advance(seconds=10)
    await large.say("yes", place_last_bill, "Ordered!")
    assert len(await large.orders()) == 1


async def test_a_second_large_order_needs_two_yeses_of_its_own(large, fake_clock):
    for orders in (0, 1):
        await large.say("yes", place_last_bill, "Hm")
        assert len(await large.orders()) == orders
        fake_clock.advance(seconds=10)
    await large.say("the same again", [add("d2", 7)], [BILL], "₹2,120. Order it?")
    fake_clock.advance(seconds=10)
    await large.say("yes", place_last_bill, "Are you sure?")
    assert len(await large.orders()) == 1


async def test_large_and_over_the_budget_still_takes_two(open_chat, menu, fake_clock):
    chat = await open_chat(budget=300)
    await chat.say("d2 x 7", [add("d2", 7)], [BILL], "₹2,120, ₹1,820 over. Order it?")
    raise_it = [("set_budget", {"amount": 2120})]
    for steps, orders in (([raise_it, place_last_bill], 0), ([place_last_bill], 1)):
        fake_clock.advance(seconds=10)
        await chat.say("yes", *steps, "Hm")
        assert len(await chat.orders()) == orders


async def test_the_button_places_a_large_order(large):
    bill = result_of(large.model.requests[-1][0], "preview_order")
    assert (await large.press(bill["confirmation_id"])).status_code == 201


@pytest.mark.parametrize(
    ("text", "input_type", "orders"),
    [
        ("yes", "hands_free", 0),
        ("haan ji", "hands_free", 0),
        ("Yes, place the order", "hands_free", 1),
        ("haan order kar do", "hands_free", 1),
        ("yes", "tap", 1),
    ],
)
async def test_hands_free_needs_three_words(chat, text, input_type, orders):
    await chat.say("d1", [add()], [BILL], "₹220", input_type="hands_free")
    await chat.say(text, place_last_bill, "Done", input_type=input_type)
    assert len(await chat.orders()) == orders


async def test_a_made_up_confirmation_id_is_refused(chat):
    for made_up in ("not an id", "3f0c8d21-0000-4000-8000-000000000000"):
        await chat.say("yes", [("place_order", {"confirmation_id": made_up})], "Sorry")
        await chat.refusal()
    assert await chat.orders() == []


async def test_the_button_places_the_order_and_genie_knows(chat):
    events = await chat.say("d1", [add()], [BILL], "₹220. Order?")
    response = await chat.press(only(events, "bill")["bill"]["confirmation_id"])
    assert response.status_code == 201
    [order] = await chat.orders()

    *_, pressed = (await chat.saved())["messages"]
    assert pressed["input_type"] == "button"
    assert pressed["items"][0]["order_id"] == order["id"]

    await chat.say("did it work?", "Yes, it is placed.")
    messages, _ = chat.model.requests[-1]
    assert "placed, for ₹220" in str(messages)


async def test_the_button_only_takes_bills_from_this_chat(chat, open_chat):
    await chat.say("d1", [add()], "Added")
    elsewhere = await chat.client.post("/api/orders/preview", json={}, headers=chat.user)
    assert (await chat.press(elsewhere.json()["confirmation_id"])).status_code == 404

    other = await open_chat()
    events = await other.say("d1", [add()], [BILL], "₹220. Order?")
    others_bill = only(events, "bill")["bill"]["confirmation_id"]
    assert (await chat.press(others_bill)).status_code == 404
    chat.id = other.id
    assert (await chat.press(others_bill)).status_code == 404
    assert (await chat.send("hi")).status_code == 404
    assert await other.orders() == []


async def test_chats_are_private(chat):
    await chat.say("hello", "Hi!")
    stranger = await new_user(chat.client)
    assert (await chat.client.get("/api/genie/chat", headers=stranger)).json() is None
    response = await chat.client.delete(f"/api/genie/chats/{chat.id}/rules", headers=stranger)
    assert response.status_code == 404


def go_over_budget(amount: int):
    return [("set_budget", {"amount": amount})]


async def test_one_yes_can_go_over_the_budget(open_chat, menu):
    chat = await open_chat(budget=200)
    events = await chat.say("d1", [add()], [BILL], "₹220, which is ₹20 over. Order it?")
    assert only(events, "bill")["bill"]["over_budget_by"] == 20
    assert "₹20 over their ₹200" in result_of(chat.model.requests[-1][0], "preview_order")["next"]
    # The model has to change the budget first, so it can't go over it without noticing.
    await chat.say("yes", place_last_bill, "Hm")
    assert "set_budget" in await chat.refusal()
    assert await chat.orders() == []
    events = await chat.say("yes, go over it", go_over_budget(220), place_last_bill, "Ordered!")
    assert "Raised the budget from ₹200 to ₹220" in [event.get("label") for event in events]
    assert len(await chat.orders()) == 1


async def test_a_raised_budget_is_shown_and_needs_a_yes(open_chat, menu):
    chat = await open_chat(budget=150)
    events = await chat.say("make it 300", go_over_budget(300), "Done, ₹300 instead of ₹150")
    assert "Raised the budget from ₹150 to ₹300" in [event.get("label") for event in events]

    events = await chat.say("d1", [add()], [BILL], place_last_bill, "₹220. Order it?")
    assert await chat.orders() == []  # not in the same message as the bill
    bill = only(events, "bill")["bill"]
    assert (bill["budget"], bill["budget_raised_from"], bill["over_budget_by"]) == (300, 150, 0)
    said = result_of(chat.model.requests[-1][0], "preview_order")["next"]
    assert "raised their budget from ₹150 to ₹300" in said

    await chat.say("yes", place_last_bill, "Ordered!")
    assert len(await chat.orders()) == 1
    # The next order starts from the usual budget.
    events = await chat.say("again", [add()], [BILL], "₹70 over. Order it?")
    bill = only(events, "bill")["bill"]
    assert (bill["budget"], bill["budget_raised_from"], bill["over_budget_by"]) == (150, None, 70)


async def test_a_raise_after_the_bill_needs_a_new_bill(open_chat, menu):
    """The bill was within the budget when it was shown, so it couldn't warn the user."""
    chat = await open_chat(budget=300)
    await chat.say("d1", [add()], [BILL], "₹220. Order it?")
    await chat.say(
        "yes, but my budget is 200", go_over_budget(200), go_over_budget(250), place_last_bill, "Hm"
    )
    assert "the bill they saw didn't say so" in await chat.refusal()
    assert await chat.orders() == []

    events = await chat.say("ok", [BILL], "₹220, and I raised your budget from ₹200. Ok?")
    assert only(events, "bill")["bill"]["budget_raised_from"] == 200
    await chat.say("yes", place_last_bill, "Ordered!")
    assert len(await chat.orders()) == 1


async def test_raising_twice_still_shows_the_first_budget(open_chat, menu):
    chat = await open_chat(budget=100)
    await chat.say("more", go_over_budget(200), go_over_budget(300), "₹300 now")
    events = await chat.say("d1", [add()], [BILL], "₹220. Order it?")
    assert only(events, "bill")["bill"]["budget_raised_from"] == 100
    events = await chat.say("back to 90", go_over_budget(90), [BILL], "₹130 over")
    bill = only(events, "bill")["bill"]
    assert (bill["budget_raised_from"], bill["over_budget_by"]) == (None, 130)


@pytest.mark.parametrize(("saved", "kept"), [(None, 150), (500, 500)])
async def test_a_price_limit_becomes_the_budget_if_there_is_none(open_chat, menu, saved, kept):
    chat = await open_chat(budget=saved)
    await chat.say("under 150", [("search_restaurants", {"max_total": 150})], "Nothing fits")
    # A wider search afterwards doesn't change it.
    await chat.say("hm", [("search_restaurants", {"max_total": 400})], "What about d1?", "d1?")
    events = await chat.say("ok, d1", [add()], [BILL], "₹220. Order it?")
    bill = only(events, "bill")["bill"]
    assert (bill["budget"], bill["over_budget_by"]) == (kept, max(0, 220 - kept))


async def test_the_button_may_go_over_the_budget(open_chat, menu):
    chat = await open_chat(budget=200)
    events = await chat.say("d1", [add()], [BILL], "₹220, which is over. Order it?")
    pressed = await chat.press(only(events, "bill")["bill"]["confirmation_id"])
    assert pressed.status_code == 201
