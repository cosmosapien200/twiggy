"""Requests that arrive together, each with its own database connection so they really compete."""

import asyncio
from collections import Counter
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DeliveryFeeTier, Dish, Offer
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fake_clock")

REQUESTS = 8


@pytest.fixture
async def dish(committing_engine) -> Dish:
    dish = make_dish()
    async with AsyncSession(committing_engine, expire_on_commit=False) as session:
        await save(
            session,
            make_restaurant(dishes=[dish]),
            DeliveryFeeTier(max_distance_km=2, fee_paise=2000),
        )
    return dish


async def send_together(client, url, body, user) -> Counter[int | str]:
    """Send the same request many times at once, and count the status codes and crashes."""
    responses = await asyncio.gather(
        *(client.post(url, json=body, headers=user) for _ in range(REQUESTS)),
        return_exceptions=True,  # wait for them all, or cleaning up could deadlock
    )
    return Counter(
        type(response).__name__ if isinstance(response, BaseException) else response.status_code
        for response in responses
    )


async def test_one_confirmation_id_places_one_order(concurrent_client, dish):
    client, user = concurrent_client, await new_user(concurrent_client)
    await client.post("/api/carts/items", json={"dish_id": dish.id}, headers=user)
    shown = (await client.post("/api/orders/preview", json={}, headers=user)).json()

    body = {"confirmation_id": shown["confirmation_id"]}
    statuses = await send_together(client, "/api/orders", body, user)
    assert statuses == {201: 1, 409: REQUESTS - 1}
    assert len((await client.get("/api/orders", headers=user)).json()) == 1


async def test_every_add_to_a_new_cart_counts(concurrent_client, dish):
    client, user = concurrent_client, await new_user(concurrent_client)
    statuses = await send_together(client, "/api/carts/items", {"dish_id": dish.id}, user)
    assert statuses == {200: REQUESTS}
    [cart] = (await client.get("/api/carts", headers=user)).json()
    assert [item["quantity"] for item in cart["items"]] == [REQUESTS]


@pytest.mark.usefixtures("coupons_on")
async def test_a_single_use_coupon_works_on_one_of_many_carts(
    concurrent_client, committing_engine, dish
):
    client, user = concurrent_client, await new_user(concurrent_client)
    dishes = [make_dish(f"x{n}") for n in range(REQUESTS)]
    async with AsyncSession(committing_engine) as session:
        await save(
            session,
            *(make_restaurant(f"x{n}", dishes=[dish]) for n, dish in enumerate(dishes)),
            Offer(
                code="ONCE",
                title="₹50 off",
                discount_type="flat",
                amount_off_paise=5000,
                scope="all",
                max_uses_per_user=1,
                starts_at=datetime(2026, 12, 1, tzinfo=UTC),
            ),
        )
    bills = []
    for n in range(REQUESTS):
        await client.post("/api/carts/items", json={"dish_id": f"x{n}"}, headers=user)
        body = {"coupon_code": "ONCE", "restaurant_id": f"x{n}"}
        bills.append((await client.post("/api/orders/preview", json=body, headers=user)).json())

    responses = await asyncio.gather(
        *(
            client.post(
                "/api/orders", json={"confirmation_id": bill["confirmation_id"]}, headers=user
            )
            for bill in bills
        )
    )
    assert Counter(r.status_code for r in responses) == {201: 1, 409: REQUESTS - 1}
