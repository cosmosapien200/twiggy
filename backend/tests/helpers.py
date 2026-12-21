from httpx import AsyncClient

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "default_budget": 500}
PASSWORD = "correct horse battery"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def sign_up(client: AsyncClient, email: str = "asha@example.com", **profile) -> str:
    response = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": PASSWORD, "profile": PROFILE | profile},
    )
    assert response.status_code == 201, response.text
    return response.json()["token"]
