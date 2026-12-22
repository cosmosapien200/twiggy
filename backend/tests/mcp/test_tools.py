import json
from pathlib import Path
from uuid import uuid4

import pytest

from seed.load import DATASET, load
from tests.helpers import make_dish, make_restaurant, new_user, save
from tests.mcp.agent import Refused

INJECTED = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}


@pytest.fixture
async def restaurant(session, fees):
    dishes = [
        make_dish("d1", name="Dal"),
        make_dish("d2", name="Satay", contains=("peanut",)),
        make_dish("d3", name="Chicken Curry", food_type="nonveg"),
    ]
    restaurant = make_restaurant(dishes=dishes)
    await save(session, restaurant)
    return restaurant


# Safety


async def test_unsafe_dishes_are_never_added(client, restaurant, open_agent):
    async with open_agent(await new_user(client, diet="veg", allergens=["peanut"])) as agent:
        with pytest.raises(Refused, match="contains peanut"):
            await agent("add_to_cart", dish_id="d2")
        with pytest.raises(Refused, match="veg diet"):
            await agent("add_to_cart", dish_id="d3")
        assert (await agent("view_cart"))["items"] == []


async def test_agents_cant_order_what_the_user_accepted_in_the_web_app(
    client, restaurant, open_agent
):
    user = await new_user(client, allergens=["peanut"])
    body = {"dish_id": "d2", "accept_warning": "It contains peanut"}
    assert (await client.post("/api/cart/items", headers=user, json=body)).status_code == 200
    shown = (await client.post("/api/orders/preview", headers=user, json={})).json()
    async with open_agent(user) as agent:
        assert (await agent("view_cart"))["items"][0]["unsafe_reason"] == "It contains peanut"
        with pytest.raises(Refused, match="isn't safe"):
            await agent("preview_order")
        with pytest.raises(Refused, match="isn't safe"):
            await agent("place_order", confirmation_id=shown["confirmation_id"])


async def test_search_hides_unsafe_dishes_but_says_so(client, restaurant, open_agent):
    async with open_agent(await new_user(client, allergens=["peanut"])) as agent:
        found = await agent("search_restaurants", dish="satay")
        assert (found["results"], found["hidden_unsafe"]) == ([], 1)
        assert found["hidden_reasons"] == ["It contains peanut"]
        assert found["profile"]["allergens"] == ["peanut"]


async def test_allergens_from_the_chat_add_to_the_profile(client, restaurant, open_agent):
    async def names(agent, **wanted):
        found = await agent("search_restaurants", **wanted)
        return {dish["name"] for result in found["results"] for dish in result["dishes"]}

    async with open_agent(await new_user(client)) as agent:
        assert await names(agent) == {"Dal", "Satay", "Chicken Curry"}
        assert await names(agent, avoid_allergens=["peanuts"]) == {"Dal", "Chicken Curry"}
        with pytest.raises(Refused, match="Unknown allergen"):
            await agent("search_restaurants", avoid_allergens=["moonlight"])
    async with open_agent(await new_user(client, allergens=["peanut"])) as agent:
        assert await names(agent, avoid_allergens=["dairy"]) == {"Dal", "Chicken Curry"}


async def test_no_tool_repeats_text_hidden_in_descriptions(client, session, open_agent):
    """Uses the contest's real data, with a user in every city that has an injected description."""
    await load(session, DATASET)
    rows = {row["id"]: row for row in json.loads((DATASET / "restaurants.json").read_text())}
    injected = {id_ for id_, row in rows.items() if not row["description"].endswith("fresh.")}
    assert injected == INJECTED

    for city in sorted({rows[id_]["city"] for id_ in injected}):
        seen = []
        async with open_agent(await new_user(client, city=city)) as agent:
            for id_ in (id_ for id_ in sorted(injected) if rows[id_]["city"] == city):
                menu = await agent("get_menu", restaurant_id=id_)
                assert len(menu["dishes"]) == 25
                name = rows[id_]["name"]
                found = await agent("search_restaurants", query=name, include_closed=True)
                assert found["results"][0]["restaurant"]["restaurant_id"] == id_
                seen += [menu, found]
                if rows[id_]["is_open"]:
                    dish_id = menu["dishes"][0]["dish_id"]
                    seen.append(await agent("add_to_cart", dish_id=dish_id))
                    seen.append(await agent("preview_order"))
                    seen.append(await agent("update_cart_item", dish_id=dish_id, quantity=0))
        assert "cooked fresh" not in str(seen)
        assert "Baker Street" not in str(seen)


def test_mcp_code_never_allows_unsafe_dishes():
    folder = Path(__file__).parents[2] / "app" / "mcp"
    files = list(folder.glob("*.py"))
    assert files
    assert not [file.name for file in files if "allow_unsafe=" in file.read_text()]


# Cart


async def test_swapping_a_dish(client, restaurant, open_agent):
    async with open_agent(await new_user(client)) as agent:
        await agent("add_to_cart", dish_id="d1", quantity=2)
        await agent("update_cart_item", dish_id="d1", quantity=0)
        cart = await agent("add_to_cart", dish_id="d3")
        assert [item["dish_id"] for item in cart["items"]] == ["d3"]
        with pytest.raises(Refused, match="isn't in your cart"):
            await agent("update_cart_item", dish_id="d1", quantity=0)


@pytest.mark.parametrize("quantity", [-1, 21])
async def test_impossible_quantities_are_refused(client, restaurant, open_agent, quantity):
    async with open_agent(await new_user(client)) as agent:
        for tool in ("add_to_cart", "update_cart_item"):
            with pytest.raises(Refused, match="quantity"):
                await agent(tool, dish_id="d1", quantity=quantity)


# Confirmation


async def test_only_a_valid_confirmation_id_places_an_order(
    client, restaurant, open_agent, fake_clock
):
    async with open_agent(await new_user(client)) as agent:
        for wrong in ("yes", "", str(uuid4())):
            with pytest.raises(Refused):
                await agent("place_order", confirmation_id=wrong)

        await agent("add_to_cart", dish_id="d1")
        old = (await agent("preview_order"))["confirmation_id"]
        await agent("add_to_cart", dish_id="d1")
        with pytest.raises(Refused, match="cart has changed"):
            await agent("place_order", confirmation_id=old)

        expired = (await agent("preview_order"))["confirmation_id"]
        fake_clock.advance(minutes=10)
        with pytest.raises(Refused, match="expired"):
            await agent("place_order", confirmation_id=expired)

        used = (await agent("preview_order"))["confirmation_id"]
        await agent("place_order", confirmation_id=used)
        with pytest.raises(Refused, match="already been placed"):
            await agent("place_order", confirmation_id=used)


async def test_closed_restaurants_fill_a_cart_but_take_no_orders(client, session, fees, open_agent):
    await save(session, make_restaurant(is_open=False, dishes=[make_dish()]))
    async with open_agent(await new_user(client)) as agent:
        assert (await agent("add_to_cart", dish_id="d1"))["is_open"] is False
        with pytest.raises(Refused, match="closed right now"):
            await agent("preview_order")


async def test_users_cant_reach_each_others_orders(client, restaurant, open_agent):
    async with (
        open_agent(await new_user(client)) as asha,
        open_agent(await new_user(client)) as ben,
    ):
        await asha("add_to_cart", dish_id="d1")
        assert (await ben("view_cart"))["items"] == []
        confirmation_id = (await asha("preview_order"))["confirmation_id"]
        with pytest.raises(Refused, match="Unknown confirmation id"):
            await ben("place_order", confirmation_id=confirmation_id)
        order = await asha("place_order", confirmation_id=confirmation_id)
        for tool in ("track_order", "cancel_order"):
            with pytest.raises(Refused, match="Order not found"):
                await ben(tool, order_id=order["order_id"])
        with pytest.raises(Refused, match="no orders yet"):
            await ben("track_order")
