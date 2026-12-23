"""People can order unsafe food in the web app after accepting a warning. Agents never can.

The routes are the web app's. The MCP server will call the services without allow_unsafe, so those
tests call the services the same way.
"""

from uuid import UUID

import pytest

from app.cart import service as cart_service
from app.cart.schemas import AddItemInput, ChangeQuantityInput
from app.core.errors import UnsafeDishError
from app.orders import service as order_service
from app.search import service as search_service
from app.search.schemas import SearchInput
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fees", "fake_clock")

PEANUT = "It contains peanut"


@pytest.fixture
async def dishes(session):
    dishes = [
        make_dish("d1", name="Dal"),
        make_dish("d2", name="Satay", contains=("peanut",)),
        make_dish("d3", name="Tofu", contains=("soy",)),
    ]
    await save(session, make_restaurant(dishes=dishes))
    return dishes


@pytest.fixture
async def user(client, dishes):
    return await new_user(client, allergens=["peanut"])


async def user_id(client, user) -> UUID:
    return UUID((await client.get("/api/auth/me", headers=user)).json()["id"])


async def add(client, user, dish, accept_warning=None):
    body = {"dish_id": dish.id, "accept_warning": accept_warning}
    return await client.post("/api/carts/items", json=body, headers=user)


async def change(client, user, dish, **body):
    return await client.put(f"/api/carts/items/{dish.id}", json=body, headers=user)


async def read_cart(client, user) -> list[dict]:
    carts = (await client.get("/api/carts", headers=user)).json()
    return [item for cart in carts for item in cart["items"]]


async def preview(client, user):
    return await client.post("/api/orders/preview", json={}, headers=user)


async def place(client, user, confirmation_id):
    body = {"confirmation_id": confirmation_id}
    return await client.post("/api/orders", json=body, headers=user)


async def set_allergens(client, user, *allergens):
    profile = {"diet": "nonveg", "allergens": allergens, "city": "Bengaluru"}
    response = await client.put("/api/profile", json=profile, headers=user)
    assert response.status_code == 200


# In the web app


async def test_warning_must_be_accepted_before_adding(client, user, dishes):
    refused = await add(client, user, dishes[1])
    assert refused.status_code == 422
    assert refused.json() == {
        "detail": "Satay isn't safe for you. It contains peanut.",
        "dish_id": dishes[1].id,
        "warning": PEANUT,
    }
    assert (await add(client, user, dishes[1], "yes")).status_code == 422  # not what was shown
    assert await read_cart(client, user) == []

    assert (await add(client, user, dishes[1], refused.json()["warning"])).status_code == 200
    [item] = await read_cart(client, user)
    assert (item["unsafe_reason"], item["needs_confirmation"]) == (PEANUT, False)


async def test_accepted_dish_can_be_ordered_and_the_warning_is_kept(client, user, dishes):
    await add(client, user, dishes[0])
    await add(client, user, dishes[1], PEANUT)
    shown = (await preview(client, user)).json()
    warnings = {item["name"]: item["warning"] for item in shown["items"]}
    assert warnings == {"Dal": None, "Satay": PEANUT}
    placed = await place(client, user, shown["confirmation_id"])
    assert placed.status_code == 201
    assert placed.json()["items"] == shown["items"]


async def test_changing_the_quantity_does_not_ask_again(client, user, dishes):
    await add(client, user, dishes[1], PEANUT)
    assert (await change(client, user, dishes[1], quantity=3)).status_code == 200
    assert (await add(client, user, dishes[1])).status_code == 200


async def test_new_allergies_need_new_confirmations(client, user, dishes):
    await add(client, user, dishes[0])
    await add(client, user, dishes[1], PEANUT)
    await add(client, user, dishes[2])
    confirmation_id = (await preview(client, user)).json()["confirmation_id"]

    await set_allergens(client, user, "peanut", "soy")
    assert (await place(client, user, confirmation_id)).status_code == 422
    assert [item["needs_confirmation"] for item in await read_cart(client, user)] == [
        False,
        False,
        True,
    ]
    assert (await preview(client, user)).json()["warning"] == "It contains soy"
    accepted = await change(client, user, dishes[2], quantity=1, accept_warning="It contains soy")
    assert accepted.status_code == 200
    assert (await preview(client, user)).status_code == 200


async def test_two_dishes_that_need_confirming_do_not_block_each_other(client, dishes):
    user = await new_user(client)
    await add(client, user, dishes[1])
    await add(client, user, dishes[2])
    await set_allergens(client, user, "peanut", "soy")
    for dish, warning in ((dishes[1], PEANUT), (dishes[2], "It contains soy")):
        assert (await preview(client, user)).status_code == 422
        response = await change(client, user, dish, quantity=1, accept_warning=warning)
        assert response.status_code == 200
    assert (await preview(client, user)).status_code == 200


async def test_a_warning_cannot_be_accepted_before_it_exists(client, user, dishes):
    await add(client, user, dishes[2], "It contains soy")  # still safe, so there is no warning
    await set_allergens(client, user, "soy")
    assert (await preview(client, user)).status_code == 422


async def test_search_shows_unsafe_dishes_only_on_request(client, user):
    async def found(**params) -> dict[str, str | None]:
        response = await client.get("/api/restaurants", params=params, headers=user)
        [result] = response.json()["results"]
        return {dish["name"]: dish["unsafe_reason"] for dish in result["dishes"]}

    assert await found() == {"Dal": None, "Tofu": None}
    assert await found(include_unsafe=True) == {"Dal": None, "Tofu": None, "Satay": PEANUT}


# For agents


async def test_agent_cannot_add_an_unsafe_dish_even_by_accepting(client, session, user, dishes):
    data = AddItemInput(dish_id=dishes[1].id, accept_warning=PEANUT)
    with pytest.raises(UnsafeDishError):
        await cart_service.add_item(session, await user_id(client, user), data)


async def test_agent_cannot_use_what_was_accepted_in_the_web_app(client, session, user, dishes):
    await add(client, user, dishes[1], PEANUT)
    confirmation_id = UUID((await preview(client, user)).json()["confirmation_id"])
    user = await user_id(client, user)
    more = ChangeQuantityInput(quantity=2, accept_warning=PEANUT)
    for attempt in (
        lambda: cart_service.change_quantity(session, user, dishes[1].id, more),
        lambda: order_service.preview_order(session, user, None),
        lambda: order_service.place_order(session, user, confirmation_id),
    ):
        with pytest.raises(UnsafeDishError):
            await attempt()
        await session.rollback()
    assert await order_service.list_orders(session, user) == []


async def test_agent_never_finds_unsafe_dishes(client, session, user):
    wanted = SearchInput(include_unsafe=True)
    found = await search_service.search(session, await user_id(client, user), wanted)
    assert [dish.name for dish in found.results[0].dishes] == ["Dal", "Tofu"]
