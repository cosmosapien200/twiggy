from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, DishAllergen, Restaurant
from app.safety.types import Allergen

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


BENGALURU = (12.9716, 77.5946)  # where users without coordinates are


def make_restaurant(external_id: str = "r1", **overrides) -> Restaurant:
    """A restaurant at the city centre, so it is 0 km from users without coordinates."""
    values = {
        "external_id": external_id,
        "name": f"Restaurant {external_id}",
        "city": "Bengaluru",
        "latitude": BENGALURU[0],
        "longitude": BENGALURU[1],
        "rating": 4.0,
    }
    return Restaurant(**values | overrides)


def make_dish(external_id: str = "d1", contains: tuple[str, ...] = (), **overrides) -> Dish:
    """A safe vegetarian dish for ₹200 that takes 15 minutes."""
    values = {
        "external_id": external_id,
        "name": f"Dish {external_id}",
        "cuisine": "North Indian",
        "food_type": "veg",
        "allergens_known": True,
        "allergens": [DishAllergen(allergen=Allergen(label)) for label in contains],
        "spice_level": 1,
        "price_paise": 20000,
        "prep_minutes": 15,
        "rating": 4.0,
    }
    return Dish(**values | overrides)


async def save(session: AsyncSession, *rows) -> None:
    session.add_all(rows)
    await session.commit()


async def new_user(client: AsyncClient, **profile) -> dict[str, str]:
    """Create a user and return the headers for calling the API as them."""
    body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"} | profile
    response = await client.post("/api/eval/token", json=body)
    assert response.status_code == 200, response.text
    return auth(response.json()["token"])
