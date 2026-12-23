from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, contains_eager, joinedload, selectinload

from app.catalog.models import Dish, Restaurant
from app.core.errors import NotFoundError
from app.safety.rules import why_unsafe
from app.safety.types import Allergen, Diet, FoodType


@dataclass(frozen=True)
class DishFilter:
    text: str | None = None  # in the dish or restaurant name
    dish: str | None = None  # in the dish name only
    cuisine: str | None = None
    veg_only: bool = False
    jain_only: bool = False
    min_rating: float | None = None  # the restaurant's rating
    min_spice: int | None = None
    max_spice: int | None = None


async def find_dishes(session: AsyncSession, city: str, wanted: DishFilter) -> list[Dish]:
    """Return a city's available dishes that match, with their restaurants and allergens."""
    query = (
        select(Dish)
        .join(Dish.restaurant)
        .where(Restaurant.city == city, Dish.is_available)
        .options(contains_eager(Dish.restaurant), selectinload(Dish.allergens))
    )
    if wanted.text:
        query = query.where(
            or_(
                Dish.name.icontains(wanted.text, autoescape=True),
                Restaurant.name.icontains(wanted.text, autoescape=True),
            )
        )
    if wanted.dish:
        query = query.where(Dish.name.icontains(wanted.dish, autoescape=True))
    if wanted.cuisine:
        query = query.where(
            func.lower(func.coalesce(Dish.cuisine, Restaurant.cuisine)) == wanted.cuisine.lower()
        )
    if wanted.veg_only:
        query = query.where(Dish.food_type == FoodType.VEG)
    if wanted.jain_only:
        query = query.where(Dish.is_jain)
    if wanted.min_rating is not None:
        query = query.where(Restaurant.rating >= wanted.min_rating)
    if wanted.min_spice is not None:
        query = query.where(Dish.spice_level >= wanted.min_spice)
    if wanted.max_spice is not None:
        query = query.where(Dish.spice_level <= wanted.max_spice)
    return list(await session.scalars(query))


async def list_open_cuisines(session: AsyncSession, city: str) -> list[str]:
    cuisine = func.coalesce(Dish.cuisine, Restaurant.cuisine)
    query = (
        select(cuisine)
        .join(Dish.restaurant)
        .where(Restaurant.city == city, Restaurant.is_open, Dish.is_available)
        .distinct()
        .order_by(cuisine)
    )
    return [name for name in await session.scalars(query) if name]


async def get_dishes(session: AsyncSession, ids: Collection[str]) -> dict[str, Dish]:
    """Return the dishes that exist, by id, with their restaurants and allergens."""
    dishes = await session.scalars(
        select(Dish)
        .where(Dish.id.in_(ids))
        .options(joinedload(Dish.restaurant), selectinload(Dish.allergens))
    )
    return {dish.id: dish for dish in dishes}


async def find_cheaper_twins(session: AsyncSession, ids: Collection[str]) -> dict[str, Dish]:
    """For each of these dishes, the cheapest with the same name at the same restaurant.

    Dishes that are the cheapest themselves are left out.
    """
    twin = aliased(Dish)
    rows = await session.execute(
        select(Dish.id, twin)
        .join(twin, (twin.restaurant_id == Dish.restaurant_id) & (twin.name == Dish.name))
        .where(Dish.id.in_(ids), twin.is_available, twin.price_paise < Dish.price_paise)
        .order_by(twin.price_paise.desc(), twin.id)  # so that the cheapest is kept
    )
    return {dish_id: cheaper for dish_id, cheaper in rows}


async def find_restaurant(session: AsyncSession, restaurant_id: str) -> Restaurant | None:
    return await session.get(Restaurant, restaurant_id)


async def get_restaurant_with_menu(session: AsyncSession, restaurant_id: str) -> Restaurant:
    restaurant = await session.get(
        Restaurant,
        restaurant_id,
        options=[selectinload(Restaurant.dishes).selectinload(Dish.allergens)],
        populate_existing=True,  # or one already in the session comes back without its menu
    )
    if restaurant is None:
        raise NotFoundError("Restaurant not found")
    return restaurant


def open_hours(restaurant: Restaurant) -> str | None:
    """The opening hours in the dataset's format, such as "10:00-23:00".

    They are only for display. Restaurant.is_open decides whether it takes orders.
    """
    if restaurant.opens_at is None or restaurant.closes_at is None:
        return None
    return f"{restaurant.opens_at:%H:%M}-{restaurant.closes_at:%H:%M}"


def cuisine_of(dish: Dish) -> str:
    """The dish's own cuisine, or else its restaurant's."""
    return dish.cuisine or dish.restaurant.cuisine


def unsafe_reason(dish: Dish, diet: Diet, avoid: Collection[Allergen]) -> str | None:
    return why_unsafe(
        diet=diet,
        avoid=avoid,
        food_type=dish.food_type,
        is_jain=dish.is_jain,
        allergens=[row.allergen for row in dish.allergens],
        allergens_known=dish.allergens_known,
        text=f"{dish.name} {dish.description or ''}",
    )


def is_allergen_safe(dish: Dish, allergens: Collection[Allergen]) -> bool:
    """Whether a dish is safe for these allergies, for someone who eats everything."""
    return unsafe_reason(dish, Diet.NONVEG, allergens) is None
