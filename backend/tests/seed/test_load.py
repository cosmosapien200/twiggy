import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.models import Dish, Offer, Restaurant
from seed.generate import generate
from seed.load import load


@pytest.fixture
def folder(tmp_path):
    def write(**changes):
        for name, rows in (generate() | changes).items():
            (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
        return tmp_path

    return write


async def count(session, table) -> int:
    return await session.scalar(select(func.count()).select_from(table))


async def test_loads_everything_faithfully(session, folder):
    await load(session, folder())
    assert await count(session, Restaurant) == 120
    assert await count(session, Dish) == 3000
    assert await count(session, Offer) == 4

    source = {row["id"]: row for row in generate()["dishes"]}
    dishes = await session.scalars(select(Dish).options(selectinload(Dish.allergens)))
    for dish in dishes:
        row = source[dish.external_id]
        assert dish.price_paise == row["price"] * 100
        assert dish.food_type == row["type"].replace("-", "")
        assert dish.is_jain == row["jain_friendly"]
        assert dish.allergens_known == (row["allergens"] is not None)
        assert bool(dish.allergens) == bool(row["allergens"])


@pytest.mark.parametrize(
    ("field", "value"), [("type", "vegetarian?"), ("allergens", ["kryptonite"])]
)
async def test_unrecognised_values_stop_the_import(session, folder, field, value):
    dishes = generate()["dishes"]
    dishes[-1][field] = value
    with pytest.raises((KeyError, ValueError)):
        await load(session, folder(dishes=dishes))


async def test_existing_data_is_only_replaced_on_request(session, folder):
    await load(session, folder())
    with pytest.raises(SystemExit):
        await load(session, folder())
    await load(session, folder(), replace=True)
    assert await count(session, Restaurant) == 120
