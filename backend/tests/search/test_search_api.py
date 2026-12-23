from datetime import UTC, datetime, time

import pytest

from app.models import Offer
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fees", "fake_clock")


async def search(client, user, **params) -> list[str]:
    """Return the names of the dishes found, in order."""
    response = await client.get("/api/restaurants", params=params, headers=user)
    assert response.status_code == 200, response.text
    return [dish["name"] for result in response.json()["results"] for dish in result["dishes"]]


async def test_result_has_correct_eta_fee_and_total(client, session):
    # 0.03 degrees north is 3.34 km in a straight line: 4.3 km by road, or 14 minutes.
    restaurant = make_restaurant(latitude=12.9716 + 0.03, dishes=[make_dish()])
    await save(session, restaurant)
    user = await new_user(client)
    result = (await client.get("/api/restaurants", headers=user)).json()["results"][0]
    assert result["restaurant"]["distance_km"] == 4.3
    assert result["restaurant"]["delivery_fee"] == 40
    assert result["dishes"][0]["eta_minutes"] == 15 + 14
    assert result["dishes"][0]["total"] == 240


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"query": "PANEER"}, {"Paneer Tikka"}),
        ({"query": "%"}, set()),  # treated as text, not as a wildcard
        ({"cuisine": "chinese"}, {"Chilli Chicken"}),
        ({"veg_only": True}, {"Paneer Tikka", "Dal"}),
        ({"min_rating": 4.5}, {"Chilli Chicken"}),
        ({"min_spice": 3}, {"Paneer Tikka", "Chilli Chicken"}),
        ({"max_spice": 1}, {"Dal"}),
        ({"max_eta_minutes": 14}, {"Dal"}),
        ({"max_total": 170}, {"Dal"}),  # ₹150 and ₹20 delivery
        ({"max_total": 169}, set()),
        ({"min_spice": 3, "veg_only": True, "max_total": 300}, {"Paneer Tikka"}),
    ],
)
async def test_filters(client, session, params, expected):
    await save(
        session,
        make_restaurant(
            "r1",
            dishes=[
                make_dish("d1", name="Paneer Tikka", spice_level=3, price_paise=25000),
                make_dish("d2", name="Dal", price_paise=15000, prep_minutes=10),
            ],
        ),
        make_restaurant(
            "r2",
            rating=4.6,
            dishes=[
                make_dish(
                    "d3",
                    name="Chilli Chicken",
                    cuisine="Chinese",
                    food_type="nonveg",
                    spice_level=4,
                    price_paise=28000,
                )
            ],
        ),
    )
    assert set(await search(client, await new_user(client), **params)) == expected


async def test_total_includes_automatic_offers(client, session):
    offer = Offer(
        title="Free delivery",
        discount_type="free_delivery",
        scope="all",
        min_order_paise=20000,
        starts_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    await save(session, offer, make_restaurant(dishes=[make_dish(price_paise=20000)]))
    assert await search(client, await new_user(client), max_total=200) == ["Dish d1"]


async def test_unsafe_dishes_are_never_found(client, session):
    dishes = [
        make_dish("d1", name="Safe"),
        make_dish("d2", name="Meat", food_type="nonveg"),
        make_dish("d3", name="Peanut", contains=("peanut",)),
        make_dish("d4", name="Unknown", allergens_known=False),
    ]
    await save(session, make_restaurant(dishes=dishes))
    user = await new_user(client, diet="veg", allergens=["peanuts"])
    assert await search(client, user) == ["Safe"]


async def test_closed_far_and_other_city_restaurants_are_left_out(client, session):
    await save(
        session,
        make_restaurant("r1", dishes=[make_dish("d1", name="Open")]),
        make_restaurant("r2", is_open=False, dishes=[make_dish("d2", name="Closed")]),
        make_restaurant("r3", latitude=13.2, dishes=[make_dish("d3", name="Far")]),
        make_restaurant("r4", city="Pune", dishes=[make_dish("d4", name="Pune")]),
        make_restaurant("r5", dishes=[make_dish("d5", name="Sold out", is_available=False)]),
    )
    user = await new_user(client)
    assert await search(client, user) == ["Open"]
    assert set(await search(client, user, include_closed=True)) == {"Open", "Closed"}


async def test_sorting(client, session):
    await save(
        session,
        make_restaurant("r1", rating=4.9, dishes=[make_dish("d1", prep_minutes=30)]),
        make_restaurant("r2", rating=4.0, dishes=[make_dish("d2", price_paise=10000)]),
        make_restaurant("r3", rating=3.0, dishes=[make_dish("d3", prep_minutes=5)]),
    )
    user = await new_user(client)
    assert (await search(client, user))[0] == "Dish d1"
    assert (await search(client, user, sort_by="price"))[0] == "Dish d2"
    assert (await search(client, user, sort_by="eta"))[0] == "Dish d3"


async def test_sorting_by_distance_puts_the_nearest_first(client, session):
    await save(
        session,
        make_restaurant("r1", rating=5, latitude=12.9716 + 0.03, dishes=[make_dish("d1")]),
        make_restaurant("r2", rating=1, dishes=[make_dish("d2")]),
        make_restaurant("r3", rating=3, dishes=[make_dish("d3")]),
    )
    user = await new_user(client)
    # r2 and r3 are equally near, so the better rated one wins.
    assert await search(client, user, sort_by="distance") == ["Dish d3", "Dish d2", "Dish d1"]


async def test_dish_filter_ignores_restaurant_names(client, session):
    await save(
        session,
        make_restaurant("r1", name="Biryani Express", dishes=[make_dish("d1", name="Brownie")]),
        make_restaurant("r2", dishes=[make_dish("d2", name="Egg Biryani")]),
    )
    user = await new_user(client)
    assert await search(client, user, dish="biryani") == ["Egg Biryani"]


async def test_result_shows_its_lowest_price_and_time(client, session):
    dishes = [make_dish(f"d{n}", rating=5) for n in range(5)]
    # Rated worst, so it isn't among the five dishes listed.
    dishes.append(make_dish("d9", rating=1, price_paise=9900, prep_minutes=5))
    await save(session, make_restaurant(dishes=dishes))
    user = await new_user(client)
    result = (await client.get("/api/restaurants", headers=user)).json()["results"][0]
    assert (result["from_price"], result["from_minutes"]) == (99, 5)


async def test_dish_types_are_only_those_the_user_can_order(client, session):
    await save(
        session,
        make_restaurant(
            "r1",
            dishes=[
                make_dish("d1", name="Masala Dosa (Large)"),
                make_dish("d2", name="Mysore Masala Dosa"),
                make_dish("d3", name="Fish Fry", food_type="nonveg"),
                make_dish("d4", name="Gulab Jamun", contains=("dairy",)),
            ],
        ),
        make_restaurant("r2", dishes=[make_dish("d5", name="Rava Dosa")]),
        make_restaurant("r3", is_open=False, dishes=[make_dish("d6", name="Idli Sambar")]),
        make_restaurant("r4", latitude=14.0, dishes=[make_dish("d7", name="Pav Bhaji")]),
        make_restaurant("r5", city="Chennai", dishes=[make_dish("d8", name="Egg Biryani")]),
    )
    user = await new_user(client, diet="veg", allergens=["dairy"])
    response = await client.get("/api/restaurants/dish-types", headers=user)
    assert response.json() == [{"name": "Dosa", "restaurants": 2}]


async def test_menu_shows_every_dish_and_explains_unsafe_ones(client, session):
    dishes = [make_dish("d1", name="Dal"), make_dish("d2", name="Satay", contains=("peanut",))]
    restaurant = make_restaurant(dishes=dishes)
    await save(session, restaurant)
    user = await new_user(client, allergens=["peanut"])
    menu = (await client.get(f"/api/restaurants/{restaurant.id}/menu", headers=user)).json()
    reasons = {dish["name"]: dish["unsafe_reason"] for dish in menu["dishes"]}
    assert reasons == {"Dal": None, "Satay": "It contains peanut"}


async def test_unknown_restaurant(client):
    response = await client.get("/api/restaurants/R999/menu", headers=await new_user(client))
    assert response.status_code == 404


@pytest.mark.parametrize("bad_id", ["R001%00", "x" * 51, "R 1"])
async def test_malformed_id_is_refused(client, bad_id):
    response = await client.get(f"/api/restaurants/{bad_id}/menu", headers=await new_user(client))
    assert response.status_code == 422


async def test_dish_without_a_cuisine_has_its_restaurants(client, session):
    dishes = [make_dish("d1", name="Dosa"), make_dish("d2", name="Pizza", cuisine="Italian")]
    await save(session, make_restaurant(cuisine="South Indian", dishes=dishes))
    user = await new_user(client)
    assert await search(client, user, cuisine="south indian") == ["Dosa"]
    assert await search(client, user, cuisine="italian") == ["Pizza"]
    menu = (await client.get("/api/restaurants/r1/menu", headers=user)).json()
    assert {dish["name"]: dish["cuisine"] for dish in menu["dishes"]} == {
        "Dosa": "South Indian",
        "Pizza": "Italian",
    }


async def test_restaurant_details(client, session):
    hours = {"opens_at": time(18), "closes_at": time(2)}
    await save(session, make_restaurant("R010", price_band=3, dishes=[make_dish()], **hours))
    menu = await client.get("/api/restaurants/R010/menu", headers=await new_user(client))
    restaurant = menu.json()["restaurant"]
    assert restaurant["id"] == "R010"
    assert restaurant["city"] == "Bengaluru"
    assert restaurant["price_band"] == 3
    assert restaurant["open_hours"] == "18:00-02:00"
    assert restaurant["is_open"] is True  # even though it is noon


async def test_extra_allergens_and_jain_only_narrow_a_search(client, session):
    dishes = [
        make_dish("d1", is_jain=True),
        make_dish("d2", contains=("peanut",), is_jain=True),
        make_dish("d3", contains=("dairy",)),
    ]
    await save(session, make_restaurant(dishes=dishes))
    user = await new_user(client, allergens=["dairy"])
    assert set(await search(client, user)) == {"Dish d1", "Dish d2"}
    assert await search(client, user, avoid_allergens=["peanuts"]) == ["Dish d1"]
    assert set(await search(client, await new_user(client), jain_only=True)) == {
        "Dish d1",
        "Dish d2",
    }
    # The web app's option to include unsafe dishes still explains them.
    response = await client.get("/api/restaurants", headers=user, params={"include_unsafe": True})
    assert response.json()["hidden_unsafe"] == 0
    response = await client.get("/api/restaurants", headers=user)
    assert response.json()["hidden_unsafe"] == 1
    assert response.json()["hidden_reasons"] == ["It contains dairy"]


@pytest.mark.parametrize(
    ("profile", "wanted", "found"),
    [
        ("nonveg", None, {"jain", "veg", "egg", "meat"}),
        ("nonveg", "eggetarian", {"jain", "veg", "egg"}),
        ("nonveg", "veg", {"jain", "veg"}),
        ("nonveg", "jain", {"jain"}),
        ("veg", None, {"jain", "veg"}),
        ("veg", "jain", {"jain"}),
        ("veg", "nonveg", {"jain", "veg", "egg", "meat"}),
    ],
)
async def test_the_diet_picker(client, session, profile, wanted, found):
    dishes = [
        make_dish("jain", is_jain=True),
        make_dish("veg"),
        make_dish("egg", food_type="egg", contains=("egg",)),
        make_dish("meat", food_type="nonveg"),
        make_dish("nutty", food_type="nonveg", contains=("peanut",)),
    ]
    await save(session, make_restaurant(dishes=dishes))
    user = await new_user(client, diet=profile, allergens=["peanut"])
    params = {"diet": wanted} if wanted else {}
    response = await client.get("/api/restaurants", headers=user, params=params)
    shown = {dish["id"]: dish for result in response.json()["results"] for dish in result["dishes"]}
    assert set(shown) == found  # and never the peanuts
    outside = {"egg", "meat"} if profile == "veg" else set()
    assert {name for name, dish in shown.items() if dish["unsafe_reason"]} == found & outside
