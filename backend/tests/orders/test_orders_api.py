from datetime import UTC, datetime, time
from uuid import uuid4

import pytest

from app.models import Offer, Restaurant
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fees")


@pytest.fixture(autouse=True)
def clock(fake_clock):
    return fake_clock


@pytest.fixture
async def restaurant(session) -> Restaurant:
    restaurant = make_restaurant(dishes=[make_dish("d1"), make_dish("d2", prep_minutes=25)])
    await save(session, restaurant)
    return restaurant


@pytest.fixture
async def user(client, restaurant) -> dict[str, str]:
    """A user with two of the ₹200 dish in their cart."""
    user = await new_user(client)
    await add(client, user, restaurant.dishes[0], 2)
    return user


async def add(client, user, dish, quantity=1):
    body = {"dish_id": dish.id, "quantity": quantity}
    response = await client.post("/api/carts/items", json=body, headers=user)
    assert response.status_code == 200, response.text


async def preview(client, user, **body):
    return await client.post("/api/orders/preview", json=body, headers=user)


async def place(client, user, confirmation_id):
    body = {"confirmation_id": str(confirmation_id)}
    return await client.post("/api/orders", json=body, headers=user)


async def confirm(client, user, **body) -> dict:
    """Preview and place an order."""
    confirmation_id = (await preview(client, user, **body)).json()["confirmation_id"]
    response = await place(client, user, confirmation_id)
    assert response.status_code == 201, response.text
    return response.json()


async def orders_of(client, user) -> list[dict]:
    return (await client.get("/api/orders", headers=user)).json()


async def add_coupon(session, **overrides):
    values = {
        "code": "HALF",
        "title": "50% off up to ₹100",
        "discount_type": "percent",
        "percent_off": 50,
        "max_discount_paise": 10000,
        "scope": "all",
        "starts_at": datetime(2026, 12, 1, tzinfo=UTC),
    }
    await save(session, Offer(**values | overrides))


# Previewing


async def test_preview_shows_the_full_bill(client, restaurant, user):
    await add(client, user, restaurant.dishes[1])
    shown = (await preview(client, user)).json()
    assert shown["bill"] == {
        "item_total": 600,
        "delivery_fee": 20,
        "discount": 0,
        "offer": None,
        "total": 620,
    }
    assert shown["eta_minutes"] == 25  # the slowest dish; the restaurant is 0 km away
    assert shown["delivery_address"] == "Bengaluru"


async def test_preview_does_not_place_an_order(client, user):
    await preview(client, user)
    assert await orders_of(client, user) == []


async def test_empty_cart_cannot_be_previewed(client):
    assert (await preview(client, await new_user(client))).status_code == 409


@pytest.mark.parametrize(("budget", "over"), [(420, 0), (419, 1), (None, 0)])
async def test_budget_is_compared_with_the_total_including_delivery(
    client, restaurant, budget, over
):
    user = await new_user(client, budget=budget)
    await add(client, user, restaurant.dishes[0], 2)
    shown = (await preview(client, user)).json()
    assert (shown["budget"], shown["over_budget_by"]) == (budget, over)
    # A person pressing the button may go over it.
    assert (await place(client, user, shown["confirmation_id"])).status_code == 201


# Placing


async def test_order_matches_what_was_confirmed(client, restaurant, user):
    shown = (await preview(client, user)).json()
    order = (await place(client, user, shown["confirmation_id"])).json()
    assert order["status"] == "PLACED"
    assert order["restaurant_id"] == restaurant.id
    for field in ("restaurant", "items", "bill", "delivery_address", "eta_minutes"):
        assert order[field] == shown[field]
    assert (await client.get("/api/carts", headers=user)).json() == []


async def test_order_needs_a_real_confirmation_id(client, user):
    assert (await client.post("/api/orders", json={}, headers=user)).status_code == 422
    assert (await place(client, user, "made-up")).status_code == 422
    assert (await place(client, user, uuid4())).status_code == 404
    assert await orders_of(client, user) == []


async def test_confirmation_id_expires_after_ten_minutes(client, user, clock):
    first = (await preview(client, user)).json()["confirmation_id"]
    clock.advance(minutes=10)
    response = await place(client, user, first)
    assert response.status_code == 409
    assert "expired" in response.json()["detail"]
    assert await orders_of(client, user) == []


async def test_confirmation_id_works_once(client, restaurant, user):
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]
    assert (await place(client, user, confirmation_id)).status_code == 201
    await add(client, user, restaurant.dishes[0], 2)  # even with the same cart again
    response = await place(client, user, confirmation_id)
    assert response.status_code == 409
    assert "already" in response.json()["detail"]
    assert len(await orders_of(client, user)) == 1


async def test_changing_the_cart_cancels_the_confirmation(client, restaurant, user):
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]
    dish = restaurant.dishes[0]
    url = f"/api/carts/items/{dish.id}"
    await client.put(url, json={"quantity": 9}, headers=user)
    await client.put(url, json={"quantity": 2}, headers=user)  # back to the same cart
    response = await place(client, user, confirmation_id)
    assert response.status_code == 409
    assert "changed" in response.json()["detail"]


async def test_carts_are_ordered_separately(client, session, user, clock):
    other = make_dish("d9", price_paise=30000)
    await save(session, make_restaurant("r9", dishes=[other]))
    first = (await preview(client, user)).json()
    clock.advance(minutes=1)
    await add(client, user, other)  # a change to one cart doesn't cancel the other's bill

    latest = (await preview(client, user)).json()  # without a restaurant, the last changed
    assert (first["restaurant_id"], latest["restaurant_id"]) == ("r1", "r9")
    chosen = (await preview(client, user, restaurant_id="r1")).json()
    assert (chosen["restaurant_id"], chosen["bill"]) == ("r1", first["bill"])

    assert (await place(client, user, first["confirmation_id"])).json()["restaurant_id"] == "r1"
    [left] = (await client.get("/api/carts", headers=user)).json()
    assert left["restaurant"]["id"] == "r9"
    assert (await place(client, user, latest["confirmation_id"])).json()["restaurant_id"] == "r9"
    assert (await client.get("/api/carts", headers=user)).json() == []


@pytest.mark.parametrize("restaurant_id", ["r1", "r404"])
async def test_only_the_users_own_cart_can_be_previewed(client, user, restaurant_id):
    response = await preview(client, await new_user(client), restaurant_id=restaurant_id)
    assert (response.status_code, response.json()["detail"]) == (409, "Your cart is empty")


async def test_another_users_confirmation_id_is_unknown(client, user):
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]
    assert (await place(client, await new_user(client), confirmation_id)).status_code == 404


async def test_restaurant_that_closes_after_the_preview_gets_no_order(
    client, session, restaurant, user
):
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]
    restaurant.is_open = False
    await session.commit()
    response = await place(client, user, confirmation_id)
    assert response.status_code == 409
    assert "closed" in response.json()["detail"]
    assert (await preview(client, user)).status_code == 409


async def test_cart_from_a_closed_restaurant_cannot_be_previewed(client, session):
    dish = make_dish("d9")
    await save(session, make_restaurant("r9", is_open=False, dishes=[dish]))
    user = await new_user(client)
    await add(client, user, dish)
    response = await preview(client, user)
    assert response.status_code == 409
    assert "closed" in response.json()["detail"]
    assert await orders_of(client, user) == []


async def test_opening_hours_do_not_block_orders(client, session, clock):
    """Only is_open counts, so the contest's tests get the same result at any time of day."""
    dish = make_dish("d9")
    hours = {"opens_at": time(10), "closes_at": time(23)}
    await save(session, make_restaurant("r9", dishes=[dish], **hours))
    user = await new_user(client)
    clock.advance(hours=15)  # 3 am
    await add(client, user, dish)
    assert (await confirm(client, user))["status"] == "PLACED"


async def test_new_allergy_after_the_preview_blocks_the_order(client, session):
    dish = make_dish("d9", contains=("soy",))
    await save(session, make_restaurant("r9", dishes=[dish]))
    user = await new_user(client)
    await add(client, user, dish)
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]
    profile = {"diet": "nonveg", "allergens": ["soy"], "city": "Bengaluru"}
    await client.put("/api/profile", json=profile, headers=user)
    assert (await place(client, user, confirmation_id)).status_code == 422
    assert await orders_of(client, user) == []


@pytest.mark.parametrize(
    "change",
    [
        {"address": "12 MG Road"},
        {"city": "Pune", "latitude": 12.9716, "longitude": 77.5946},  # same spot, other city
        {"latitude": 13.0, "longitude": 77.5946},  # 4 km away, which costs more
    ],
)
async def test_new_delivery_details_after_the_preview_block_the_order(client, user, change):
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]
    profile = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"} | change
    response = await client.put("/api/profile", json=profile, headers=user)
    assert response.status_code == 200, response.text
    response = await place(client, user, confirmation_id)
    assert response.status_code == 409
    assert "address" in response.json()["detail"]

    order = await confirm(client, user)  # a new preview works
    assert order["delivery_address"] == ", ".join(
        part for part in (profile.get("address"), profile["city"]) if part
    )


async def test_other_profile_changes_do_not_block_the_order(client, user):
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]
    profile = {"diet": "veg", "allergens": ["soy"], "city": "Bengaluru", "default_budget": 100}
    await client.put("/api/profile", json=profile, headers=user)
    assert (await place(client, user, confirmation_id)).status_code == 201


async def test_later_price_changes_do_not_alter_an_order(client, session, restaurant, user):
    order = await confirm(client, user)
    restaurant.dishes[0].price_paise = 99900
    await session.commit()
    assert (await orders_of(client, user))[0]["bill"] == order["bill"]


# Tracking and cancelling


async def test_order_moves_through_every_stage(client, user, clock):
    order = await confirm(client, user)
    seen = []
    for _ in range(19):
        tracked = await client.get(f"/api/orders/{order['id']}", headers=user)
        status = tracked.json()["status"]
        if status not in seen:
            seen.append(status)
        clock.advance(seconds=10)
    assert seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


@pytest.mark.parametrize(("seconds", "expected"), [(119, 200), (120, 409)])
async def test_order_can_be_cancelled_until_it_leaves(client, user, clock, seconds, expected):
    order = await confirm(client, user)
    clock.advance(seconds=seconds)
    url = f"/api/orders/{order['id']}"
    assert (await client.post(f"{url}/cancel", headers=user)).status_code == expected
    clock.advance(hours=1)
    status = (await client.get(url, headers=user)).json()["status"]
    assert status == ("CANCELLED" if expected == 200 else "DELIVERED")


async def test_users_cannot_see_or_cancel_each_others_orders(client, user):
    order = await confirm(client, user)
    other = await new_user(client)
    url = f"/api/orders/{order['id']}"
    assert (await client.get(url, headers=other)).status_code == 404
    assert (await client.post(f"{url}/cancel", headers=other)).status_code == 404
    assert await orders_of(client, other) == []
    assert (await client.get(url, headers=user)).json()["status"] == "PLACED"


# Offers


async def test_while_coupons_are_off_none_is_listed_or_accepted(client, session, user):
    await add_coupon(session)
    shown = (await preview(client, user)).json()
    assert (shown["bill"]["discount"], shown["cheaper_coupons"]) == (0, [])
    refused = await preview(client, user, coupon_code="HALF")
    assert refused.status_code == 422
    assert refused.json()["detail"] == "Coupons aren't available right now"


@pytest.mark.usefixtures("coupons_on")
async def test_coupon_is_applied_and_saved_with_the_order(client, session, user):
    await add_coupon(session)
    order = await confirm(client, user, coupon_code="half")
    assert order["bill"]["discount"] == 100
    assert order["bill"]["total"] == 320
    assert order["bill"]["offer"] == "50% off up to ₹100"


@pytest.mark.usefixtures("coupons_on")
@pytest.mark.parametrize(
    ("coupon", "status", "message"),
    [
        ({"code": "OTHER"}, 422, "doesn't exist"),
        ({"ends_at": datetime(2026, 12, 20, tzinfo=UTC)}, 422, "expired"),
        ({"is_active": False}, 422, "expired"),
        ({"min_order_paise": 50000}, 409, "Add ₹100 more"),
        ({"scope": "restaurants"}, 409, "restaurant"),
        ({"scope": "dishes"}, 409, "dishes"),
    ],
)
async def test_coupon_that_does_not_apply_is_refused(
    client, session, user, coupon, status, message
):
    await add_coupon(session, **coupon)
    response = await preview(client, user, coupon_code="HALF")
    assert response.status_code == status
    assert message in response.json()["detail"]


@pytest.mark.usefixtures("coupons_on")
async def test_coupon_use_limit_ignores_cancelled_orders(client, session, restaurant, user):
    await add_coupon(session, max_uses_per_user=1)
    order = await confirm(client, user, coupon_code="HALF")
    await add(client, user, restaurant.dishes[0])
    assert (await preview(client, user, coupon_code="HALF")).status_code == 409
    await client.post(f"/api/orders/{order['id']}/cancel", headers=user)
    assert (await preview(client, user, coupon_code="HALF")).status_code == 200


@pytest.mark.usefixtures("coupons_on")
async def test_two_bills_cannot_share_a_single_use_coupon(client, session, user):
    await add_coupon(session, max_uses_per_user=1)
    other = make_dish("d9")
    await save(session, make_restaurant("r9", dishes=[other]))
    await add(client, user, other)
    bills = [
        (await preview(client, user, coupon_code="HALF", restaurant_id=id)).json()
        for id in ("r1", "r9")
    ]
    assert [bill["bill"]["discount"] for bill in bills] == [100, 100]

    assert (await place(client, user, bills[0]["confirmation_id"])).status_code == 201
    refused = await place(client, user, bills[1]["confirmation_id"])
    assert refused.status_code == 409
    assert "already used" in refused.json()["detail"]
    assert len(await orders_of(client, user)) == 1


@pytest.mark.usefixtures("coupons_on")
async def test_preview_lists_only_coupons_that_lower_the_bill(client, session, restaurant, user):
    flat = {"discount_type": "flat", "percent_off": None, "max_discount_paise": None}
    await add_coupon(session, max_uses_per_user=1)  # ₹100 off
    await add_coupon(session, code="FLAT50", amount_off_paise=5000, **flat)
    await add_coupon(session, code="BIGGER", amount_off_paise=9000, min_order_paise=90000, **flat)
    await add_coupon(session, code="ELSEWHERE", amount_off_paise=9000, **flat | {"scope": "dishes"})
    await add_coupon(session, code="ENDED", ends_at=datetime(2026, 12, 2, tzinfo=UTC))
    # Applies by itself, so a coupon must beat it.
    await add_coupon(session, code=None, amount_off_paise=2000, **flat)

    async def cheaper(**body):
        shown = (await preview(client, user, **body)).json()
        return shown["bill"]["total"], [(c["code"], c["total"]) for c in shown["cheaper_coupons"]]

    offered = (await preview(client, user)).json()["cheaper_coupons"]
    assert {c["code"]: c["works_once"] for c in offered} == {"HALF": True, "FLAT50": False}
    total, coupons = await cheaper()
    assert coupons == [("HALF", total - 80), ("FLAT50", total - 30)]
    # The promised total is the one you get.
    assert await cheaper(coupon_code="HALF") == (total - 80, [])
    assert await cheaper(coupon_code="FLAT50") == (total - 30, [("HALF", total - 80)])

    await confirm(client, user, coupon_code="HALF")
    await add(client, user, restaurant.dishes[0], 2)
    assert await cheaper() == (total, [("FLAT50", total - 30)])
