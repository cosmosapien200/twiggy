"""The contest's hidden tests depend on this endpoint, so its contract must not change."""

from datetime import timedelta

import pytest
from sqlalchemy import text

from tests.helpers import auth

BODY = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}


async def create(client, **changes):
    return await client.post("/api/eval/token", json=BODY | changes)


async def read_profile(client, token):
    return (await client.get("/api/profile", headers=auth(token))).json()


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
async def test_creates_a_user_with_the_given_profile(client, diet):
    response = await create(client, diet=diet)
    assert response.status_code == 200
    assert list(response.json()) == ["token"]
    assert await read_profile(client, response.json()["token"]) == {
        "diet": diet,
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "address": None,
        "latitude": None,
        "longitude": None,
        "default_budget": 500,
    }


async def test_tokens_last_until_the_contest_ends(client, session):
    await create(client)
    lasts = await session.scalar(text("SELECT expires_at - now() FROM auth_tokens"))
    assert lasts > timedelta(days=45)


async def test_each_call_creates_a_new_user(client):
    tokens = [(await create(client)).json()["token"] for _ in range(2)]
    users = [
        (await client.get("/api/auth/me", headers=auth(token))).json()["id"] for token in tokens
    ]
    assert users[0] != users[1]


async def test_no_allergens_is_allowed(client):
    response = await create(client, allergens=[])
    assert (await read_profile(client, response.json()["token"]))["allergens"] == []


async def test_common_city_names_are_understood(client):
    response = await create(client, city="bangalore")
    assert (await read_profile(client, response.json()["token"]))["city"] == "Bengaluru"


@pytest.mark.parametrize(
    "changes",
    [{"diet": "keto"}, {"allergens": ["kryptonite"]}, {"city": "Atlantis"}, {"budget": 0}],
)
async def test_values_we_cannot_honour_are_rejected(client, changes):
    assert (await create(client, **changes)).status_code == 422
