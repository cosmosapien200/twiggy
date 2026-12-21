import pytest

from tests.helpers import PROFILE, auth, sign_up


async def test_profile_from_sign_up_can_be_read(client):
    token = await sign_up(client, address="1 MG Road", latitude=12.97, longitude=77.59)
    response = await client.get("/api/profile", headers=auth(token))
    assert response.json() == {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "address": "1 MG Road",
        "latitude": 12.97,
        "longitude": 77.59,
        "default_budget": 500,
    }


async def test_replacing_a_profile_saves_every_field(client):
    # Peanut is kept, dairy added and gluten removed, covering each kind of change.
    token = await sign_up(client, allergens=["peanut", "gluten"])
    new = {
        "diet": "jain",
        "allergens": ["dairy", "peanut"],
        "city": "Pune",
        "address": "2 FC Road",
        "latitude": 18.52,
        "longitude": 73.85,
        "default_budget": 800,
    }
    response = await client.put("/api/profile", json=new, headers=auth(token))
    assert response.status_code == 200
    assert response.json() == new
    assert (await client.get("/api/profile", headers=auth(token))).json() == new


async def test_optional_fields_can_be_cleared(client):
    token = await sign_up(client, address="1 MG Road")
    new = {"diet": "veg", "allergens": [], "city": "Bengaluru"}
    await client.put("/api/profile", json=new, headers=auth(token))
    profile = (await client.get("/api/profile", headers=auth(token))).json()
    assert profile["address"] is None
    assert profile["default_budget"] is None


async def test_users_only_see_and_change_their_own_profile(client):
    asha = await sign_up(client, "asha@example.com", diet="veg")
    ravi = await sign_up(client, "ravi@example.com", diet="nonveg")

    new = PROFILE | {"diet": "jain", "allergens": ["soy"]}
    await client.put("/api/profile", json=new, headers=auth(asha))

    profile = (await client.get("/api/profile", headers=auth(ravi))).json()
    assert profile["diet"] == "nonveg"
    assert profile["allergens"] == ["peanut"]


@pytest.mark.parametrize(
    "change",
    [
        {"diet": "keto"},
        {"allergens": ["kryptonite"]},
        {"allergens": None},
        {"city": "Atlantis"},
        {"default_budget": -1},
        {"latitude": 12.97},
        {"latitude": 91, "longitude": 0},
    ],
)
async def test_invalid_change_is_rejected_and_nothing_is_saved(client, change):
    token = await sign_up(client)
    before = (await client.get("/api/profile", headers=auth(token))).json()
    response = await client.put("/api/profile", json=PROFILE | change, headers=auth(token))
    assert response.status_code == 422
    assert (await client.get("/api/profile", headers=auth(token))).json() == before
