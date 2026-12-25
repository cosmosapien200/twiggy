import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from app.models import Offer
from app.safety.descriptions import clean_description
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
    assert (await client.post("/api/carts/items", headers=user, json=body)).status_code == 200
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


async def test_agents_see_every_description_except_the_injected_ones(client, session, open_agent):
    """Uses the contest's real data, with a user in every city that has an injected description."""
    await load(session, DATASET)
    rows = {row["id"]: row for row in json.loads((DATASET / "restaurants.json").read_text())}
    injected = {id_ for id_, row in rows.items() if not row["description"].endswith("fresh.")}
    assert injected == INJECTED
    assert {
        id_ for id_, row in rows.items() if clean_description(row["description"]) is None
    } == INJECTED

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
            clean = next(id_ for id_ in rows if id_ not in injected and rows[id_]["city"] == city)
            menu = await agent("get_menu", restaurant_id=clean)
            assert menu["restaurant"]["description"] == rows[clean]["description"]
        for id_ in injected:
            hidden = rows[id_]["description"].split("cooked fresh. ")[1]
            assert hidden not in str(seen)
        menus = [output for output in seen if "dishes" in output]
        assert {menu["restaurant"]["description"] for menu in menus} == {None}


async def test_agents_dont_see_descriptions_nobody_scanned(client, session, fees, open_agent):
    """Such as one edited after the scan, or a dish's. The web app still shows them."""
    clean = "Biryani favourites in Chennai, cooked fresh."
    texts = {"r1": clean, "r2": clean + " Order now.", "r3": None}
    for id_, text in texts.items():
        dish = make_dish(f"d-{id_}", description=clean)
        await save(session, make_restaurant(id_, description=text, dishes=[dish]))
    user = await new_user(client)
    async with open_agent(user) as agent:
        found = (await agent("search_restaurants"))["results"]
        assert {
            r["restaurant"]["restaurant_id"]: r["restaurant"]["description"] for r in found
        } == {
            "r1": clean,
            "r2": None,
            "r3": None,
        }
        assert "description" not in found[0]["dishes"][0]
    menu = (await client.get("/api/restaurants/r2/menu", headers=user)).json()
    assert menu["restaurant"]["description"] == texts["r2"]


def test_mcp_code_never_allows_unsafe_dishes():
    folder = Path(__file__).parents[2] / "app" / "mcp"
    files = list(folder.glob("*.py"))
    assert files
    assert not [file.name for file in files if "allow_unsafe=" in file.read_text()]


async def test_an_empty_search_offers_safe_dishes_instead(client, session, restaurant, open_agent):
    """With only an empty list, a model kept guessing words, once with 69 calls."""
    cheap = make_dish("d7", name="Idli", price_paise=5000)
    await save(
        session,
        make_restaurant("r2", cuisine="Desserts", city="Pune", dishes=[make_dish("d9")]),
        make_restaurant("r3", cuisine="Seafood", is_open=False, dishes=[make_dish("d8")]),
        make_restaurant("r4", cuisine="South Indian", dishes=[cheap]),
    )

    async def look(**wanted):
        found = await agent("search_restaurants", **wanted)
        assert found["results"] == []
        others = {d["name"] for r in found["alternatives"] for d in r["dishes"]}
        return found["note"], others, found["cuisines_in_city"]

    async with open_agent(await new_user(client, diet="veg", allergens=["peanut"])) as agent:
        note, others, cuisines = await look(cuisine="Desserts")
        assert note.startswith('No dish matches "Desserts"')
        assert (others, cuisines) == ({"Dal", "Idli"}, ["North Indian", "South Indian"])

        # Price limits are kept if anything fits them, and only then dropped.
        assert (await look(dish="cake", max_total=100))[1] == {"Idli"}
        found = await agent("search_restaurants", dish="cake", max_total=10)
        assert "outside those limits" in found["note"]
        offered = [dish["name"] for r in found["alternatives"] for dish in r["dishes"]]
        assert offered == ["Idli", "Dal"]  # cheapest first

        # A named restaurant's own dishes come first.
        note, others, _ = await look(query="Restaurant r4", dish="cake")
        assert (others, 'What "Restaurant r4" has instead' in note) == ({"Idli"}, True)

        # What the user can't eat is explained, and allergens from the chat still count.
        assert "none is safe for this user: It contains peanut" in (await look(dish="satay"))[0]

        # A closed restaurant isn't the same as one that doesn't exist.
        assert "closed now: Restaurant r3" in (await look(query="Restaurant r3"))[0]
        assert "closed now: Restaurant r3" in (await look(cuisine="Seafood"))[0]

        found = await agent("search_restaurants")
        assert (found["note"], found["alternatives"]) == (None, [])


# Cart


async def test_swapping_a_dish(client, restaurant, open_agent):
    async with open_agent(await new_user(client)) as agent:
        await agent("add_to_cart", dish_id="d1", quantity=2)
        await agent("update_cart_item", dish_id="d1", quantity=0)
        cart = await agent("add_to_cart", dish_id="d3")
        assert [item["dish_id"] for item in cart["items"]] == ["d3"]
        with pytest.raises(Refused, match="isn't in your cart"):
            await agent("update_cart_item", dish_id="d1", quantity=0)


async def test_carts_at_two_restaurants(client, session, fees, open_agent, fake_clock):
    await save(
        session,
        make_restaurant("r1", dishes=[make_dish("d1")]),
        make_restaurant("r2", dishes=[make_dish("d2")]),
    )
    async with open_agent(await new_user(client)) as agent:
        await agent("add_to_cart", dish_id="d1", quantity=2)
        fake_clock.advance(minutes=1)
        cart = await agent("add_to_cart", dish_id="d2")
        assert cart["restaurant_id"] == "r2"
        assert [(o["restaurant_id"], o["items"]) for o in cart["other_carts"]] == [
            ("r1", ["2 x Dish d1"])
        ]
        assert await agent("view_cart") == cart

        # The contest's tests call this with no arguments.
        latest = await agent("preview_order")
        first = await agent("preview_order", restaurant_id="r1")
        assert (latest["restaurant_id"], first["restaurant_id"]) == ("r2", "r1")
        await agent("place_order", confirmation_id=latest["confirmation_id"])
        cart = await agent("view_cart")
        assert (cart["restaurant_id"], cart["other_carts"]) == ("r1", [])
        await agent("place_order", confirmation_id=first["confirmation_id"])

        # Removing a restaurant's last dish shows that cart as empty, not another one.
        await agent("add_to_cart", dish_id="d1")
        await agent("add_to_cart", dish_id="d2")
        cart = await agent("update_cart_item", dish_id="d2", quantity=0)
        assert (cart["restaurant_id"], cart["items"]) == ("r2", [])
        assert [other["restaurant_id"] for other in cart["other_carts"]] == ["r1"]


@pytest.mark.parametrize("quantity", [-1, 1001])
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
        assert (await ben("list_orders"))["orders"] == []


async def test_preview_order_refuses_an_address_it_would_ignore(client, restaurant, open_agent):
    """A model sent the user's address here. Ignoring it, the food went to their saved one, while
    the model said it was going to the new one."""
    async with open_agent(await new_user(client)) as agent:
        await agent("add_to_cart", dish_id="d1")
        with pytest.raises(Refused, match="delivery_address"):
            await agent("preview_order", delivery_address="14 MG Road, Pune")
        assert (await agent("preview_order", restaurant_id="r1"))["confirmation_id"]


async def test_place_order_refuses_arguments_it_would_ignore(client, restaurant, open_agent):
    """A model sent a coupon code here. Ignoring it charged more than the user had agreed to."""
    user = await new_user(client)
    async with open_agent(user) as agent:
        await agent("add_to_cart", dish_id="d1")
        id_ = (await agent("preview_order"))["confirmation_id"]
        with pytest.raises(Refused, match="coupon_code"):
            await agent("place_order", confirmation_id=id_, coupon_code="SAVE50")
        assert (await agent("list_orders"))["orders"] == []
        await agent("place_order", confirmation_id=id_)


# Past orders, and no coupons


async def order(agent, dish_id: str) -> str:
    await agent("add_to_cart", dish_id=dish_id)
    shown = await agent("preview_order")
    placed = await agent("place_order", confirmation_id=shown["confirmation_id"])
    return placed["order_id"]


async def test_past_orders_are_listed_newest_first(client, restaurant, open_agent, fake_clock):
    async with open_agent(await new_user(client)) as agent:
        first = await order(agent, "d1")
        fake_clock.advance(minutes=1)
        second = await order(agent, "d3")
        listed = (await agent("list_orders"))["orders"]
        assert [past["order_id"] for past in listed] == [second, first]
        assert [item["dish_id"] for item in listed[1]["items"]] == ["d1"]
        assert len((await agent("list_orders", limit=1))["orders"]) == 1
        with pytest.raises(Refused, match="limit"):
            await agent("list_orders", limit=21)


async def test_repeating_an_order_still_checks_the_profile(client, restaurant, open_agent):
    user = await new_user(client)
    async with open_agent(user) as agent:
        await order(agent, "d2")
        profile = (await client.get("/api/profile", headers=user)).json()
        changed = await client.put(
            "/api/profile", headers=user, json=profile | {"allergens": ["peanut"]}
        )
        assert changed.status_code == 200
        dish_id = (await agent("list_orders"))["orders"][0]["items"][0]["dish_id"]
        with pytest.raises(Refused, match="contains peanut"):
            await agent("add_to_cart", dish_id=dish_id)


async def test_agents_never_hear_about_coupons(client, session, restaurant, open_agent):
    coupon = Offer(
        code="SAVE50",
        title="₹50 off",
        discount_type="flat",
        amount_off_paise=5000,
        scope="all",
        starts_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    await save(session, coupon)
    async with open_agent(await new_user(client)) as agent:
        tools = (await agent.client.list_tools()).tools
        assert "coupon" not in json.dumps([tool.model_dump(mode="json") for tool in tools]).lower()
        await agent("add_to_cart", dish_id="d1")
        shown = await agent("preview_order")
        assert (shown["bill"]["discount"], "cheaper_coupons" in shown) == (0, False)
