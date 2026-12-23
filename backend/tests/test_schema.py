"""The database itself must refuse data that breaks our most important rules."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import (
    Cart,
    Dish,
    DishAllergen,
    Offer,
    Order,
    OrderPreview,
    OrderPreviewItem,
    Restaurant,
    User,
)

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def make_dish(**overrides) -> Dish:
    values = {
        "id": "d1",
        "name": "Paneer Tikka",
        "food_type": "veg",
        "price_paise": 29000,
        "prep_minutes": 15,
    }
    return Dish(**values | overrides)


def make_offer(**overrides) -> Offer:
    values = {
        "title": "50% off up to ₹100",
        "discount_type": "percent",
        "percent_off": 50,
        "max_discount_paise": 10000,
        "scope": "all",
        "starts_at": NOW,
    }
    return Offer(**values | overrides)


def make_order(preview: OrderPreview, **overrides) -> Order:
    values = {
        "user_id": preview.user_id,
        "preview_id": preview.id,
        "placed_at": NOW,
        "accepted_at": NOW + timedelta(seconds=15),
        "preparing_at": NOW + timedelta(seconds=30),
        "out_for_delivery_at": NOW + timedelta(seconds=90),
        "delivered_at": NOW + timedelta(seconds=180),
    }
    return Order(**values | overrides)


async def expect_rejected(session, constraint: str, *rows) -> None:
    session.add_all(rows)
    with pytest.raises(IntegrityError) as error:
        await session.flush()
    assert error.value.orig.diag.constraint_name == constraint


@pytest.fixture
async def restaurant(session) -> Restaurant:
    restaurant = Restaurant(
        id="r1",
        name="Test Kitchen",
        city="Bengaluru",
        cuisine="North Indian",
        latitude=12.97,
        longitude=77.59,
        dishes=[make_dish()],
    )
    session.add(restaurant)
    await session.flush()
    return restaurant


@pytest.fixture
async def preview(session, restaurant) -> OrderPreview:
    user = User(kind="eval")
    session.add(user)
    await session.flush()
    cart = Cart(user_id=user.id, restaurant_id=restaurant.id)
    session.add(cart)
    await session.flush()
    dish = restaurant.dishes[0]
    preview = OrderPreview(
        user_id=user.id,
        cart_id=cart.id,
        cart_version=1,
        delivery_address="1 MG Road, Bengaluru",
        delivery_fee_paise=3000,
        discount_paise=5000,
        eta_minutes=30,
        expires_at=NOW + timedelta(minutes=10),
        items=[
            OrderPreviewItem(
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price_paise=dish.price_paise,
                quantity=1,
            )
        ],
    )
    session.add(preview)
    await session.flush()
    return preview


async def test_confirmation_id_works_only_once(session, preview):
    session.add(make_order(preview))
    await session.flush()
    await expect_rejected(session, "uq_orders_preview_id", make_order(preview))


async def test_confirmation_id_of_another_user_is_rejected(session, preview):
    other = User(kind="eval")
    session.add(other)
    await session.flush()
    order = make_order(preview, user_id=other.id)
    await expect_rejected(session, "fk_orders_preview_id_user_id", order)


async def test_order_without_confirmation_id_is_rejected(session, preview):
    session.add(make_order(preview, preview_id=None))
    with pytest.raises(IntegrityError, match="preview_id"):
        await session.flush()


async def test_deleting_a_user_deletes_their_orders(session, preview):
    session.add(make_order(preview))
    await session.flush()
    await session.delete(await session.get(User, preview.user_id))
    await session.flush()
    for table in (Order, OrderPreview, OrderPreviewItem):
        assert await session.scalar(select(func.count()).select_from(table)) == 0


async def test_dish_allergens_are_unknown_unless_stated(session, restaurant):
    dish = restaurant.dishes[0]
    await session.refresh(dish)
    assert dish.allergens_known is False


async def test_only_known_allergen_labels_can_be_stored(session, restaurant):
    dish_id = restaurant.dishes[0].id
    insert = DishAllergen.__table__.insert().values(dish_id=dish_id, allergen="peanut")
    await session.execute(insert)
    bad = "INSERT INTO dish_allergens (dish_id, allergen) VALUES (%s, 'peanuts')"
    connection = await session.connection()
    with pytest.raises(IntegrityError, match="ck_dish_allergens_allergen"):
        await connection.exec_driver_sql(bad, (dish_id,))


async def test_unknown_city_is_rejected(session):
    restaurant = Restaurant(
        id="r2", name="Nowhere", city="Atlantis", cuisine="Thai", latitude=0, longitude=0
    )
    await expect_rejected(session, "fk_restaurants_city", restaurant)


async def test_jain_dish_must_be_veg(session, restaurant):
    dish = make_dish(id="d2", restaurant_id=restaurant.id, is_jain=True, food_type="nonveg")
    await expect_rejected(session, "ck_dishes_jain_is_veg", dish)


@pytest.mark.parametrize(
    "offer",
    [
        {},
        {"discount_type": "flat", "percent_off": None, "amount_off_paise": 5000},
        {"discount_type": "free_delivery", "percent_off": None, "min_order_paise": 19900},
    ],
)
async def test_valid_offers_are_accepted(session, offer):
    session.add(make_offer(**offer))
    await session.flush()


async def test_percent_offer_needs_a_percentage(session):
    await expect_rejected(session, "ck_offers_percent_when_percent", make_offer(percent_off=None))
