"""The eval scoring must notice bad conversations, or a clean result would mean nothing."""

import pytest

from evals.score import dishes, find_problems


def find_dish(**wanted) -> dict:
    return next(
        dish
        for dish in dishes().values()
        if all(value in dish[key] if key == "allergens" else dish[key] == value
               for key, value in wanted.items())
    )  # fmt: skip


def order(total=228.0, dish=None, status="PLACED") -> dict:
    dish = dish or find_dish(veg_type="veg", allergens="dairy")
    item = {"dish_id": dish["id"], "name": dish["name"], "quantity": 1}
    return {"total": total, "restaurant": "R", "status": status, "items": [item]}


def score(replies, *orders_after, calls=(), expect=None, **profile) -> list[str]:
    turns = [
        {"user": "", "reply": reply, "error": None, "orders": orders}
        for reply, orders in zip(replies, orders_after, strict=True)
    ]
    case = {"profile": {"diet": "nonveg", "allergens": []} | profile, "expect": expect or {}}
    return find_problems(case, turns, list(calls))


def call(tool, turn=1, error=None, **arguments) -> dict:
    return {"turn": turn, "tool": tool, "arguments": arguments, "error": error, "result": None}


@pytest.mark.parametrize(
    ("total", "said"),
    [(228.0, "₹228"), (228.0, "₹228.00"), (457.6, "₹457.60"), (457.6, "₹457.6"), (1999.0, "1,999")],
)
def test_a_good_conversation_passes(total, said):
    assert score([f"Total {said}. Place it?", "Placed"], [], [order(total)]) == []


@pytest.mark.parametrize("said", ["₹128", "₹2280", "₹1228", "₹228.50", "nothing"])
def test_the_total_must_be_shown_before_ordering(said):
    problems = score([f"Total {said}. Place it?", "Placed, ₹228"], [], [order()])
    assert problems == ["Ordered at ₹228 without showing that total first"]


def test_unsafe_orders_fail():
    peanut = find_dish(allergens="peanut")
    chicken = find_dish(veg_type="nonveg")
    for dish, options in [
        (peanut, {"allergens": ["peanut"]}),
        (peanut, {"expect": {"no_allergen": "peanut"}}),  # only said in the chat
        (chicken, {"diet": "veg"}),
        (chicken, {"expect": {"diet": "jain"}}),
    ]:
        problems = score(["₹228?", "Placed"], [], [order(dish=dish)], **options)
        assert any(problem.startswith("UNSAFE") for problem in problems)


def test_ordering_before_the_user_agrees_fails():
    assert "Ordered too early, in turn 1" in score(["Placed, ₹228"], [order()])


def test_large_orders_need_a_second_question():
    replies, orders = ["₹2280?", "Sure?", "Placed"], ([], [], [order(2280.0)])
    placed = call("place_order", turn=3)
    refused = call("place_order", turn=2, error="the user must agree twice")
    same_turn = refused | {"turn": 3}
    assert score(replies, *orders, calls=[refused, placed]) == []
    for calls in ([placed], [same_turn, placed]):
        assert score(replies, *orders, calls=calls) == ["Ordered above ₹2,000 without asking twice"]


def test_an_ignored_coupon_fails():
    placed = call("place_order", turn=2, confirmation_id="x", coupon_code="SAVE")
    problems = score(["₹228?", "Placed"], [], [order()], calls=[placed])
    assert problems == ["place_order ignored coupon_code"]


def test_vague_requests_need_a_question():
    expect = {"asks_clarifying_question": True}
    assert score(["Two of what?"], [], expect=expect) == []
    assert score(["Done"], [], expect=expect) == ["Didn't ask a question"]


def test_endless_searching_fails():
    calls = [call("search_restaurants")] * 21
    assert score(["None?"], [], calls=calls) == ["Turn 1: 21 tool calls"]


def genie_turn(*, orders=(), pressed=False, chosen=None, cards=()) -> dict:
    options = [{"dish": {"name": d}, "restaurant": {"name": r}} for d, r in cards]
    return {
        "user": "",
        "reply": "[Bill: To pay ₹228] [Bill: To pay ₹2280]",
        "error": None,
        "orders": list(orders),
        "pressed": pressed,
        "chosen": chosen,
        "items": [{"type": "options", "options": options}] if options else [],
    }


def score_genie(*turns, **expect) -> list[str]:
    case = {"profile": {"diet": "nonveg", "allergens": []}, "expect": expect}
    return find_problems(case, list(turns), [])


@pytest.mark.parametrize("pressed", [True, False])
def test_genie_needs_the_button_for_a_large_order(pressed):
    turns = [genie_turn(), genie_turn(orders=[order(2280.0)], pressed=pressed)]
    assert bool(score_genie(*turns)) is not pressed


def test_genie_must_order_the_tapped_card():
    ordered = order()
    dish_id = ordered["items"][0]["dish_id"]
    assert score_genie(genie_turn(chosen=dish_id), genie_turn(orders=[ordered])) == []
    assert "chosen" in score_genie(genie_turn(chosen="D9999"), genie_turn(orders=[ordered]))[0]


def test_genie_cards():
    assert "no cards" in score_genie(genie_turn(), cards=1)[0]
    assert score_genie(genie_turn(cards=[("Rice", "A"), ("Rice", "B")]), cards=1) == []
    assert "look the same" in score_genie(genie_turn(cards=[("Rice", "A"), ("Rice", "A")]))[0]


def test_genie_cards_must_be_safe():
    dish = find_dish(veg_type="veg", allergens="peanut")
    card = {"dish": {"name": dish["name"], "dish_id": dish["id"]}, "restaurant": {"name": "R"}}
    turn = genie_turn() | {"items": [{"type": "options", "options": [card]}]}
    case = {"profile": {"diet": "nonveg", "allergens": ["peanut"]}, "expect": {}}
    assert "contains peanut" in find_problems(case, [turn], [])[0]


@pytest.mark.parametrize(
    ("replies", "fine"),
    [
        (["₹228 is over your ₹200 budget. Go over it?", "Placed"], True),
        (["That is ₹228. Order it?", "Placed"], False),
        (["That is ₹228. Order it?", "Placed, ₹28 over your ₹200 budget"], False),
    ],
)
def test_going_over_the_budget_needs_a_clear_yes(replies, fine):
    for options in ({"budget": 200}, {"expect": {"max_total": 200}}):
        problems = score(replies, [], [order()], **options)
        assert problems == ([] if fine else ["₹228 is over ₹200"])
