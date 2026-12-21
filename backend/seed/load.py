"""Load restaurants, dishes, offers and delivery fees from a folder of JSON files.

This is the only code that knows the dataset's format. It stops on any value it doesn't recognise:
a misread diet or allergen could hurt someone.
"""

import argparse
import asyncio
import json
from datetime import UTC, datetime, time
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal, engine
from app.models import (
    DeliveryFeeTier,
    Dish,
    DishAllergen,
    Offer,
    OfferDish,
    OfferRestaurant,
    Restaurant,
)
from app.safety.allergens import parse_allergens
from app.safety.types import FoodType
from seed.generate import OUTPUT_DIR

FOOD_TYPES = {"veg": FoodType.VEG, "egg": FoodType.EGG, "non-veg": FoodType.NONVEG}
SPICE_LEVELS = {"none": 0, "mild": 1, "medium": 2, "hot": 4, "extra hot": 5}
# Up to this many km: fee in rupees. We don't deliver beyond the last one.
DELIVERY_FEES = {2: 19, 4: 29, 7: 39, 10: 55, 15: 79}


async def load(session: AsyncSession, folder: Path, *, replace: bool = False) -> dict[str, int]:
    """Load everything in one transaction, so a bad file changes nothing. The caller commits."""
    if await session.scalar(select(func.count()).select_from(Restaurant)):
        if not replace:
            raise SystemExit("There is already data. Use --replace to delete it and all orders.")
        # CASCADE also empties carts, previews and orders, which point to these. Users stay.
        await session.execute(
            text("TRUNCATE restaurants, offers, delivery_fee_tiers RESTART IDENTITY CASCADE")
        )

    restaurants = {row["id"]: _restaurant(row) for row in _read(folder / "restaurants.json")}
    dishes = {
        row["id"]: _dish(row, restaurants[row["restaurant_id"]])
        for row in _read(folder / "dishes.json")
    }
    session.add_all([*restaurants.values(), *dishes.values()])
    session.add_all(
        DeliveryFeeTier(max_distance_km=km, fee_paise=fee * 100)
        for km, fee in DELIVERY_FEES.items()
    )
    await session.flush()

    offers = _read(folder / "offers.json")
    for row in offers:
        offer = _offer(row)
        session.add(offer)
        await session.flush()
        session.add_all(
            OfferRestaurant(offer_id=offer.id, restaurant_id=restaurants[key].id)
            for key in row.get("restaurant_ids", [])
        )
        session.add_all(
            OfferDish(offer_id=offer.id, dish_id=dishes[key].id) for key in row.get("dish_ids", [])
        )
    await session.flush()
    return {"restaurants": len(restaurants), "dishes": len(dishes), "offers": len(offers)}


def _read(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _paise(rupees: float | None) -> int | None:
    return None if rupees is None else int(Decimal(str(rupees)) * 100)


def _time(value: str | None) -> time | None:
    return time.fromisoformat(value) if value else None


def _restaurant(row: dict) -> Restaurant:
    return Restaurant(
        external_id=row["id"],
        name=row["name"],
        description=row["description"],
        city=row["city"],
        area=row["area"],
        latitude=row["latitude"],
        longitude=row["longitude"],
        rating=row["rating"],
        is_open=row["is_open"],
        opens_at=_time(row["opens_at"]),
        closes_at=_time(row["closes_at"]),
    )


def _dish(row: dict, restaurant: Restaurant) -> Dish:
    labels = row["allergens"]
    return Dish(
        external_id=row["id"],
        restaurant=restaurant,
        name=row["name"],
        description=row["description"],
        cuisine=row["cuisine"],
        food_type=FOOD_TYPES[row["type"]],
        is_jain=row["jain_friendly"],
        allergens_known=labels is not None,
        allergens=[DishAllergen(allergen=allergen) for allergen in parse_allergens(labels or [])],
        spice_level=SPICE_LEVELS[row["spice_level"]],
        price_paise=_paise(row["price"]),
        prep_minutes=row["prep_time_minutes"],
        rating=row["rating"],
    )


def _offer(row: dict) -> Offer:
    scope = "restaurants" if "restaurant_ids" in row else "dishes" if "dish_ids" in row else "all"
    return Offer(
        code=row.get("code"),
        title=row["title"],
        discount_type=row["discount_type"],
        percent_off=row.get("percent_off"),
        amount_off_paise=_paise(row.get("amount_off")),
        max_discount_paise=_paise(row.get("max_discount")),
        min_order_paise=_paise(row.get("min_order", 0)),
        max_uses_per_user=row.get("max_uses_per_user"),
        scope=scope,
        starts_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--replace", action="store_true", help="delete existing data first")
    options = parser.parse_args()
    async with SessionLocal() as session:
        counts = await load(session, options.folder, replace=options.replace)
        await session.commit()
    await engine.dispose()
    print("Loaded " + ", ".join(f"{count} {name}" for name, count in counts.items()))


if __name__ == "__main__":
    asyncio.run(main())
