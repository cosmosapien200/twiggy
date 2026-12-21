"""Above ₹2,000 the user must agree twice. The fee is ₹20, so ten dishes at ₹198 cost ₹2,000."""

import pytest
from mcp.types import ElicitResult

from tests.helpers import make_dish, make_restaurant, new_user, save
from tests.mcp.agent import Refused


@pytest.fixture
async def user(client, session, fees):
    await save(session, make_restaurant(dishes=[make_dish(price_paise=19800)]))
    return await new_user(client)


async def preview(agent, quantity: int) -> dict:
    await agent("add_to_cart", dish_id="d1", quantity=quantity)
    return await agent("preview_order")


async def order_count(client, user) -> int:
    return len((await client.get("/api/orders", headers=user)).json())


async def test_exactly_2000_needs_one_yes(open_agent, user):
    async with open_agent(user) as agent:
        shown = await preview(agent, 10)
        assert (shown["bill"]["total"], shown["is_large"]) == (2000, False)
        await agent("place_order", confirmation_id=shown["confirmation_id"])


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_more_is_refused_until_the_user_is_asked_again(client, open_agent, user, mode):
    async with open_agent(user, mode=mode) as agent:
        shown = await preview(agent, 11)
        assert (shown["bill"]["total"], shown["is_large"]) == (2198, True)
        id_ = shown["confirmation_id"]
        # Claiming a second yes before being told to ask for one doesn't work.
        with pytest.raises(Refused, match="₹2,198.*wait for their reply"):
            await agent("place_order", confirmation_id=id_, confirmed_again=True)
        with pytest.raises(Refused, match="wait for their reply"):
            await agent("place_order", confirmation_id=id_)
        assert await order_count(client, user) == 0
        await agent("place_order", confirmation_id=id_, confirmed_again=True)
        assert await order_count(client, user) == 1


async def test_a_new_preview_must_be_asked_about_again(open_agent, user):
    async with open_agent(user) as agent:
        first = await preview(agent, 11)
        with pytest.raises(Refused):
            await agent("place_order", confirmation_id=first["confirmation_id"])
        second = await preview(agent, 1)
        with pytest.raises(Refused, match="₹2,396.*wait for their reply"):
            await agent(
                "place_order", confirmation_id=second["confirmation_id"], confirmed_again=True
            )


def popup(action: str, **content):
    asked = []

    async def answer(context, params) -> ElicitResult:
        asked.append(params.message)
        return ElicitResult(action=action, content=content or None)

    return asked, answer


async def test_popup_yes_places_the_order(client, open_agent, user):
    asked, answer = popup("accept", place_order=True)
    async with open_agent(user, elicitation_callback=answer) as agent:
        shown = await preview(agent, 11)
        await agent("place_order", confirmation_id=shown["confirmation_id"])
    assert asked == ["This order comes to ₹2,198. Place it?"]
    assert await order_count(client, user) == 1


@pytest.mark.parametrize(
    "action, content", [("accept", {"place_order": False}), ("decline", {}), ("cancel", {})]
)
async def test_popup_no_orders_nothing(client, open_agent, user, action, content):
    asked, answer = popup(action, **content)
    async with open_agent(user, elicitation_callback=answer) as agent:
        id_ = (await preview(agent, 11))["confirmation_id"]
        # The agent can't overrule the user's answer.
        for confirmed_again in (False, True):
            with pytest.raises(Refused, match="didn't agree"):
                await agent("place_order", confirmation_id=id_, confirmed_again=confirmed_again)
    assert len(asked) == 2
    assert await order_count(client, user) == 0


async def test_small_orders_and_wrong_ids_show_no_popup(open_agent, user):
    asked, answer = popup("accept", place_order=True)
    async with open_agent(user, elicitation_callback=answer) as agent:
        shown = await preview(agent, 1)
        await agent("place_order", confirmation_id=shown["confirmation_id"])
        with pytest.raises(Refused, match="already been placed"):
            await agent("place_order", confirmation_id=shown["confirmation_id"])
    assert asked == []


async def test_the_web_apps_button_needs_no_second_question(client, open_agent, user):
    async with open_agent(user) as agent:
        shown = await preview(agent, 11)
    body = {"confirmation_id": shown["confirmation_id"]}
    assert (await client.post("/api/orders", headers=user, json=body)).status_code == 201
