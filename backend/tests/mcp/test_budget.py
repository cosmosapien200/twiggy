"""An agent can't order above the user's budget. One dish costs ₹200, plus ₹20 for delivery."""

import pytest

from tests.helpers import make_dish, make_restaurant, new_user, save
from tests.mcp.agent import Refused
from tests.mcp.test_large_orders import order_count, popup, preview


@pytest.fixture
async def user(client, session, fees):
    await save(session, make_restaurant(dishes=[make_dish(price_paise=20000)]))
    return await new_user(client, budget=300)


async def test_the_budget_stops_an_order_until_it_is_changed(client, open_agent, user):
    async with open_agent(user) as agent:
        shown = await preview(agent, 2)
        assert (shown["budget"], shown["over_budget_by"]) == (300, 120)
        order = {"confirmation_id": shown["confirmation_id"]}
        with pytest.raises(Refused, match="₹420, which is ₹120 over the budget of ₹300") as first:
            await agent("place_order", **order)
        assert "set_budget" not in str(first.value)  # or a model does that without asking
        # Saying that the user agreed again only counts for large orders.
        with pytest.raises(Refused, match="call set_budget first"):
            await agent("place_order", **order, confirmed_again=True)
        await agent("set_budget", amount=419)
        with pytest.raises(Refused, match="over the budget of ₹419"):
            await agent("place_order", **order)
        assert await order_count(client, user) == 0

        assert await agent("set_budget", amount=420) == {"budget": 420, "usual_budget": 300}
        await agent("place_order", **order)
        assert await order_count(client, user) == 1


async def test_the_usual_budget_returns_after_an_order(open_agent, user):
    async with open_agent(user) as agent:
        await agent("set_budget", amount=1000)
        assert (await agent("search_restaurants"))["profile"]["budget"] == 1000
        await agent("place_order", confirmation_id=(await preview(agent, 2))["confirmation_id"])
        again = await preview(agent, 2)
        assert again["budget"] == 300
        with pytest.raises(Refused, match="over the budget"):
            await agent("place_order", confirmation_id=again["confirmation_id"])


async def test_a_lower_budget_applies_to_a_bill_already_shown(open_agent, user):
    async with open_agent(user) as agent:
        shown = await preview(agent, 1)
        await agent("set_budget", amount=200)
        with pytest.raises(Refused, match="₹20 over the budget of ₹200"):
            await agent("place_order", confirmation_id=shown["confirmation_id"])


async def test_users_have_their_own_budgets(client, open_agent, user):
    async with open_agent(user) as agent:
        await agent("set_budget", amount=5000)
    async with open_agent(await new_user(client, budget=300)) as other:
        assert (await other("search_restaurants"))["profile"]["budget"] == 300


async def test_changing_the_usual_budget_replaces_the_current_one(client, open_agent, user):
    profile = (await client.get("/api/profile", headers=user)).json()
    async with open_agent(user) as agent:
        await agent("set_budget", amount=1000)
        # Saving an allergy, for example, leaves the budget alone.
        await client.put("/api/profile", headers=user, json=profile | {"allergens": ["soy"]})
        assert (await preview(agent, 1))["budget"] == 1000
        await client.put("/api/profile", headers=user, json=profile | {"default_budget": 400})
        assert (await preview(agent, 1))["budget"] == 400


async def test_an_order_can_be_both_large_and_over_the_budget(client, open_agent, user):
    async with open_agent(user) as agent:
        order = {"confirmation_id": (await preview(agent, 10))["confirmation_id"]}
        with pytest.raises(Refused, match="₹1,720 over the budget of ₹300.*must agree twice"):
            await agent("place_order", **order)
        await agent("set_budget", amount=2020)
        await agent("place_order", **order, confirmed_again=True)
        assert await order_count(client, user) == 1


async def test_a_popup_lets_the_user_decide(client, open_agent, user):
    asked, answer = popup("accept", place_order=True)
    async with open_agent(user, elicitation_callback=answer) as agent:
        await agent("place_order", confirmation_id=(await preview(agent, 2))["confirmation_id"])
    assert asked == ["This order comes to ₹420, which is ₹120 over the budget of ₹300. Place it?"]
    assert await order_count(client, user) == 1


@pytest.mark.parametrize("amount", [0, -5, 1_000_001])
async def test_impossible_budgets_are_refused(open_agent, user, amount):
    async with open_agent(user) as agent:
        with pytest.raises(Refused):
            await agent("set_budget", amount=amount)


async def test_a_search_reminds_the_agent_to_set_the_budget(open_agent, user):
    async with open_agent(user) as agent:
        for limit, reminds in [(250, True), (300, False), (100, True)]:  # nothing costs 100
            found = await agent("search_restaurants", max_total=limit)
            assert bool(found["budget_reminder"]) is reminds
        assert (await agent("search_restaurants"))["budget_reminder"] is None
        await agent("set_budget", amount=250)
        found = await agent("search_restaurants", max_total=250)
        assert found["budget_reminder"] is None
