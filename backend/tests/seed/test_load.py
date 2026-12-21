import json
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.catalog.service import open_hours
from app.models import Dish, Offer, OfferDish, OfferRestaurant, Restaurant
from seed.generate import generate
from seed.load import DATASET, load
from tests.helpers import new_user

needs_dataset = pytest.mark.skipif(
    not DATASET.exists(), reason="the contest's dataset isn't in git"
)


@pytest.fixture
def folder(tmp_path):
    def write(**changes):
        for name, rows in (generate() | changes).items():
            (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
        return tmp_path

    return write


async def count(session, table) -> int:
    return await session.scalar(select(func.count()).select_from(table))


@pytest.mark.parametrize("source", ["stand-in", pytest.param("contest", marks=needs_dataset)])
async def test_every_value_is_stored_under_its_original_id(session, folder, source):
    path = folder() if source == "stand-in" else DATASET
    await load(session, path)
    session.expunge_all()  # compare with what the database holds, not with what we built

    restaurants = await session.scalars(select(Restaurant))
    assert {row.id: _as_restaurant_row(row) for row in restaurants} == {
        row["id"]: {"area": None} | row | {"rating": Decimal(str(row["rating"]))}
        for row in json.loads((path / "restaurants.json").read_text())
    }
    dishes = await session.scalars(select(Dish).options(selectinload(Dish.allergens)))
    stored = {row.id: _as_dish_row(row) for row in dishes}
    for row in json.loads((path / "dishes.json").read_text()):
        found = stored.pop(row["id"])
        if source == "stand-in":  # it uses other names for allergens, such as "milk"
            assert (found["allergens"] is None) == (row["allergens"] is None)
            assert bool(found["allergens"]) == bool(row["allergens"])
            found["allergens"] = row["allergens"]
        elif row["allergens"]:
            row["allergens"] = sorted(row["allergens"])
        expected = {"description": None, "cuisine": None} | row
        assert found == expected | {"rating": Decimal(str(row["rating"]))}
    assert not stored


def _as_restaurant_row(restaurant: Restaurant) -> dict:
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "description": restaurant.description,
        "city": restaurant.city,
        "area": restaurant.area,
        "cuisine": restaurant.cuisine,
        "price_band": restaurant.price_band,
        "lat": restaurant.latitude,
        "lng": restaurant.longitude,
        "rating": restaurant.rating,
        "is_open": restaurant.is_open,
        "open_hours": open_hours(restaurant),
    }


def _as_dish_row(dish: Dish) -> dict:
    allergens = sorted(row.allergen.value for row in dish.allergens)
    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "description": dish.description,
        "cuisine": dish.cuisine,
        "veg_type": dish.food_type,
        "jain_friendly": dish.is_jain,
        "spice_level": dish.spice_level,
        "allergens": allergens if dish.allergens_known else None,
        "price": dish.price_paise / 100,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
    }


async def test_offers_apply_to_the_right_rows(session, folder):
    await load(session, folder())
    assert await count(session, Offer) == 3
    assert await count(session, OfferRestaurant) == 30
    names = await session.scalars(select(Dish.name).join(OfferDish, OfferDish.dish_id == Dish.id))
    assert (names := names.all())
    assert all("Biryani" in name for name in names)


@needs_dataset
async def test_contest_ids_and_profiles_work_through_the_api(client, session, fake_clock):
    await load(session, DATASET)
    await session.commit()
    user = await new_user(client)
    menu = (await client.get("/api/restaurants/R001/menu", headers=user)).json()
    assert menu["restaurant"]["id"] == "R001"
    assert len(menu["dishes"]) == 25
    cart = await client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=user)
    assert [item["dish_id"] for item in cart.json()["items"]] == ["D0001"]
    bill = (await client.post("/api/orders/preview", json={}, headers=user)).json()["bill"]
    assert bill["total"] == 343  # just the dish's price in the dataset

    for intent in json.loads((DATASET / "intents.json").read_text()):
        await new_user(client, **intent["profile"])  # fails if we reject the profile


@pytest.mark.parametrize(
    ("field", "value"),
    [("veg_type", "vegetarian?"), ("allergens", ["kryptonite"]), ("may_contain", ["peanut"])],
)
async def test_unrecognised_fields_and_values_stop_the_import(session, folder, field, value):
    dishes = generate()["dishes"]
    dishes[-1][field] = value
    with pytest.raises(ValueError):
        await load(session, folder(dishes=dishes))


async def test_existing_data_is_only_replaced_on_request(session, folder):
    await load(session, folder())
    with pytest.raises(SystemExit):
        await load(session, folder())
    await load(session, folder(), replace=True)
    assert await count(session, Restaurant) == 120
