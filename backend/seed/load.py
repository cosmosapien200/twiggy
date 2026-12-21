"""Load the contest's restaurants and dishes, plus our own delivery fees and offers.

This is the only code that knows the dataset's format. It stops on any field or value it doesn't
recognise: a misread diet or allergen could hurt someone. The dataset's ids are kept as they are,
because the contest's tests use them.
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

DATASET = Path(__file__).resolve().parents[2] / "data" / "twiggy_genie_v1"

RESTAURANT_FIELDS = set(
    "id name city cuisine description lat lng rating open_hours is_open price_band".split()
)
DISH_FIELDS = set(
    "id restaurant_id name veg_type jain_friendly spice_level allergens price prep_minutes"
    " rating".split()
)
# The stand-in data also has these.
EXTRA_FIELDS = {"area", "description", "cuisine"}
# Up to this many km: fee in rupees. We don't deliver beyond the last one. These are our numbers.
# They let every restaurant deliver to its city's centre (the farthest is 15.8 km away), and keep
# ₹100 dishes within a ₹150 budget, which some of the contest's sample requests need.
DELIVERY_FEES = {2: 19, 4: 25, 7: 35, 10: 45, 20: 49}

# The dataset has no offers, so these are ours. Amounts are in rupees.
OFFERS = [
    {
        "title": "Free delivery on orders of ₹199 or more",
        "discount_type": "free_delivery",
        "min_order": 199,
    },
    {
        "code": "TWIGGY50",
        "title": "50% off up to ₹100 on orders of ₹149 or more",
        "discount_type": "percent",
        "percent_off": 50,
        "max_discount": 100,
        "min_order": 149,
        "max_uses_per_user": 1,
    },
    {
        "code": "FLAT75",
        "title": "₹75 off orders of ₹499 or more at selected restaurants",
        "discount_type": "flat",
        "amount_off": 75,
        "min_order": 499,
        "every_nth_restaurant": 4,
    },
    {
        "code": "BIRYANI20",
        "title": "20% off biryanis",
        "discount_type": "percent",
        "percent_off": 20,
        "dish_name": "Biryani",
    },
]


async def load(session: AsyncSession, folder: Path, *, replace: bool = False) -> dict[str, int]:
    """Load everything in one transaction, so a bad file changes nothing. The caller commits."""
    if await session.scalar(select(func.count()).select_from(Restaurant)):
        if not replace:
            raise SystemExit("There is already data. Use --replace to delete it and all orders.")
        # CASCADE also empties carts, previews and orders, which point to these. Users stay.
        await session.execute(
            text("TRUNCATE restaurants, offers, delivery_fee_tiers RESTART IDENTITY CASCADE")
        )

    restaurants = {
        row["id"]: _restaurant(row) for row in _read(folder / "restaurants.json", RESTAURANT_FIELDS)
    }
    dishes = {
        row["id"]: _dish(row, restaurants[row["restaurant_id"]])
        for row in _read(folder / "dishes.json", DISH_FIELDS)
    }
    session.add_all([*restaurants.values(), *dishes.values()])
    session.add_all(
        DeliveryFeeTier(max_distance_km=km, fee_paise=fee * 100)
        for km, fee in DELIVERY_FEES.items()
    )
    await session.flush()

    for row in OFFERS:
        offer = _offer(row)
        session.add(offer)
        await session.flush()
        if step := row.get("every_nth_restaurant"):
            session.add_all(
                OfferRestaurant(offer_id=offer.id, restaurant_id=key)
                for key in list(restaurants)[::step]
            )
        if name := row.get("dish_name"):
            session.add_all(
                OfferDish(offer_id=offer.id, dish_id=dish.id)
                for dish in dishes.values()
                if name in dish.name
            )
    await session.flush()
    return {"restaurants": len(restaurants), "dishes": len(dishes), "offers": len(OFFERS)}


def _read(path: Path, fields: set[str]) -> list[dict]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if unknown := {field for row in rows for field in row} - fields - EXTRA_FIELDS:
        raise ValueError(f"{path.name} has fields we don't store: {sorted(unknown)}")
    return rows


def _paise(rupees: float | None) -> int | None:
    return None if rupees is None else int(Decimal(str(rupees)) * 100)


def _restaurant(row: dict) -> Restaurant:
    opens, closes = row["open_hours"].split("-") if row["open_hours"] else (None, None)
    return Restaurant(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        city=row["city"],
        area=row.get("area"),
        cuisine=row["cuisine"],
        price_band=row["price_band"],
        latitude=row["lat"],
        longitude=row["lng"],
        rating=row["rating"],
        is_open=row["is_open"],
        opens_at=time.fromisoformat(opens) if opens else None,
        closes_at=time.fromisoformat(closes) if closes else None,
    )


def _dish(row: dict, restaurant: Restaurant) -> Dish:
    labels = row["allergens"]  # an empty list means none, and null means not stated
    return Dish(
        id=row["id"],
        restaurant=restaurant,
        name=row["name"],
        description=row.get("description"),
        cuisine=row.get("cuisine"),
        food_type=FoodType(row["veg_type"]),
        is_jain=row["jain_friendly"],
        allergens_known=labels is not None,
        allergens=[DishAllergen(allergen=allergen) for allergen in parse_allergens(labels or [])],
        spice_level=row["spice_level"],
        price_paise=_paise(row["price"]),
        prep_minutes=row["prep_minutes"],
        rating=row["rating"],
    )


def _offer(row: dict) -> Offer:
    scope = "all"
    if "every_nth_restaurant" in row:
        scope = "restaurants"
    elif "dish_name" in row:
        scope = "dishes"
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
    parser.add_argument("folder", nargs="?", type=Path, default=DATASET)
    parser.add_argument("--replace", action="store_true", help="delete existing data first")
    options = parser.parse_args()
    if not (options.folder / "dishes.json").exists():
        raise SystemExit(f"No dataset in {options.folder}. See Data in backend/README.md")
    async with SessionLocal() as session:
        counts = await load(session, options.folder, replace=options.replace)
        await session.commit()
    await engine.dispose()
    print("Loaded " + ", ".join(f"{count} {name}" for name, count in counts.items()))


if __name__ == "__main__":
    asyncio.run(main())
