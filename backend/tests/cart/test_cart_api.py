import pytest

from app.models import Restaurant
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fees", "fake_clock")


@pytest.fixture
async def restaurant(session) -> Restaurant:
    restaurant = make_restaurant(
        dishes=[make_dish("d1"), make_dish("d2", price_paise=5000, contains=("peanut",))]
    )
    await save(session, restaurant)
    return restaurant


async def add(client, user, dish, quantity=1):
    body = {"dish_id": dish.id, "quantity": quantity}
    return await client.post("/api/carts/items", json=body, headers=user)


def contents(cart: dict) -> dict[str, int]:
    return {item["dish_id"]: item["quantity"] for item in cart["items"]}


async def read_carts(client, user) -> dict[str, dict[str, int]]:
    """Return the carts as {restaurant id: {dish id: quantity}}, the last changed first."""
    carts = (await client.get("/api/carts", headers=user)).json()
    return {cart["restaurant"]["id"]: contents(cart) for cart in carts}


async def read(client, user) -> dict[str, int]:
    """Return the only cart as {dish id: quantity}, or nothing if there is none."""
    carts = await read_carts(client, user)
    assert len(carts) < 2
    return next(iter(carts.values()), {})


async def test_new_user_has_no_carts(client):
    response = await client.get("/api/carts", headers=await new_user(client))
    assert response.json() == []


async def test_adding_changing_and_removing(client, restaurant):
    first, second = restaurant.dishes
    user = await new_user(client)
    await add(client, user, first)
    [cart] = (await add(client, user, second, 3)).json()
    assert cart["restaurant"]["name"] == restaurant.name
    assert cart["item_total"] == 200 + 3 * 50

    await add(client, user, first)  # adding again raises the quantity
    assert await read(client, user) == {first.id: 2, second.id: 3}

    await client.put(f"/api/carts/items/{first.id}", json={"quantity": 5}, headers=user)
    await client.delete(f"/api/carts/items/{second.id}", headers=user)
    assert await read(client, user) == {first.id: 5}

    response = await client.delete(f"/api/carts/{restaurant.id}", headers=user)
    assert response.json() == []
    assert await read(client, user) == {}


async def test_each_user_has_their_own_cart(client, restaurant):
    asha, ravi = await new_user(client), await new_user(client)
    dish = restaurant.dishes[0]
    await add(client, asha, dish)
    assert await read(client, ravi) == {}
    response = await client.delete(f"/api/carts/items/{dish.id}", headers=ravi)
    assert response.status_code == 404
    assert await read(client, asha) == {dish.id: 1}


@pytest.mark.parametrize(
    ("profile", "dish"),
    [
        ({"diet": "veg"}, {"food_type": "nonveg"}),
        ({"diet": "jain"}, {"food_type": "veg", "is_jain": False}),
        ({"allergens": ["peanut"]}, {"contains": ("peanut",)}),
        ({"allergens": ["peanut"]}, {"allergens_known": False}),
    ],
)
async def test_unsafe_dish_is_never_added(client, session, profile, dish):
    unsafe = make_dish("d9", **dish)
    await save(session, make_restaurant("r9", dishes=[unsafe]))
    user = await new_user(client, **profile)
    assert (await add(client, user, unsafe)).status_code == 422
    assert await read(client, user) == {}


@pytest.mark.parametrize(
    ("restaurant_values", "dish_values", "message"),
    [
        ({"latitude": 13.2}, {}, "too far"),
        ({}, {"is_available": False}, "isn't available"),
    ],
)
async def test_dish_that_cannot_be_ordered_now_is_not_added(
    client, session, restaurant_values, dish_values, message
):
    dish = make_dish("d9", **dish_values)
    await save(session, make_restaurant("r9", dishes=[dish], **restaurant_values))
    user = await new_user(client)
    response = await add(client, user, dish)
    assert response.status_code == 409
    assert message in response.json()["detail"]
    assert await read(client, user) == {}


async def test_cart_can_be_filled_while_the_restaurant_is_closed(client, session):
    dish = make_dish("d9")
    await save(session, make_restaurant("r9", is_open=False, dishes=[dish]))
    user = await new_user(client)
    response = await add(client, user, dish)
    assert response.status_code == 200
    assert response.json()[0]["restaurant"]["is_open"] is False
    response = await client.put("/api/carts/items/d9", json={"quantity": 2}, headers=user)
    assert response.status_code == 200
    assert await read(client, user) == {"d9": 2}


async def test_each_restaurant_has_its_own_cart(client, session, restaurant, fake_clock):
    first, other = restaurant.dishes[0], make_dish("d9")
    await save(session, make_restaurant("r9", dishes=[other]))
    user = await new_user(client)

    await add(client, user, first)
    fake_clock.advance(minutes=1)
    carts = (await add(client, user, other, 2)).json()
    assert [cart["restaurant"]["id"] for cart in carts] == ["r9", "r1"]  # last changed first
    assert [cart["item_total"] for cart in carts] == [400, 200]

    fake_clock.advance(minutes=1)
    await client.put("/api/carts/items/d1", json={"quantity": 3}, headers=user)
    carts = await read_carts(client, user)
    assert list(carts.items()) == [("r1", {"d1": 3}), ("r9", {"d9": 2})]

    await client.delete("/api/carts/r1", headers=user)
    assert await read_carts(client, user) == {"r9": {"d9": 2}}
    await client.delete("/api/carts/items/d9", headers=user)
    assert await read_carts(client, user) == {}


async def test_clearing_a_cart_that_does_not_exist_changes_nothing(client, restaurant):
    asha, ravi = await new_user(client), await new_user(client)
    await add(client, asha, restaurant.dishes[0])
    response = await client.delete(f"/api/carts/{restaurant.id}", headers=ravi)
    assert (response.status_code, response.json()) == (200, [])
    assert await read(client, asha) == {"d1": 1}


async def test_quantity_limits(client, restaurant):
    dish = restaurant.dishes[0]
    user = await new_user(client)
    assert (await add(client, user, dish, 0)).status_code == 422
    assert (await add(client, user, dish, 1001)).status_code == 422
    assert (await add(client, user, dish, 1000)).status_code == 200
    assert (await add(client, user, dish, 1)).status_code == 409


async def test_unknown_dish(client):
    body = {"dish_id": "D9999"}
    response = await client.post("/api/carts/items", json=body, headers=await new_user(client))
    assert response.status_code == 404
