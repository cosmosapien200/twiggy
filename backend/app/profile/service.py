from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.locations.distance import Point
from app.locations.service import find_city, get_city
from app.profile.models import Profile, ProfileAllergen
from app.profile.schemas import ProfileInput, ProfileOutput
from app.safety.types import Allergen, Diet


@dataclass(frozen=True)
class Customer:
    """What the ordering features need to know about a user."""

    diet: Diet
    allergens: frozenset[Allergen]
    city: str
    address: str  # just the city for users who haven't given one
    location: Point
    default_budget_paise: int | None


async def get_customer(session: AsyncSession, user_id: UUID) -> Customer:
    profile = await _load(session, user_id)
    if profile.latitude is not None and profile.longitude is not None:
        location = Point(profile.latitude, profile.longitude)
    else:
        city = await get_city(session, profile.city)
        location = Point(city.latitude, city.longitude)
    return Customer(
        diet=profile.diet,
        allergens=frozenset(row.allergen for row in profile.allergens),
        city=profile.city,
        address=f"{profile.address}, {profile.city}" if profile.address else profile.city,
        location=location,
        default_budget_paise=profile.default_budget_paise,
    )


async def get_profile(session: AsyncSession, user_id: UUID) -> ProfileOutput:
    return _to_output(await _load(session, user_id))


async def add_profile(session: AsyncSession, user_id: UUID, data: ProfileInput) -> None:
    """Add a new user's profile. The caller commits, so user and profile are saved together."""
    profile = Profile(user_id=user_id, allergens=[])
    await _apply(session, profile, data)
    session.add(profile)


async def replace_profile(
    session: AsyncSession, user_id: UUID, data: ProfileInput
) -> ProfileOutput:
    profile = await _load(session, user_id)
    await _apply(session, profile, data)
    await session.commit()
    return _to_output(profile)


async def _load(session: AsyncSession, user_id: UUID) -> Profile:
    # Every user gets a profile when they are created, so a missing one is a bug.
    return await session.get_one(Profile, user_id, options=[selectinload(Profile.allergens)])


async def _apply(session: AsyncSession, profile: Profile, data: ProfileInput) -> None:
    city = await find_city(session, data.city)
    profile.diet = data.diet
    profile.city = city.name
    profile.address = data.address
    profile.latitude = data.latitude
    profile.longitude = data.longitude
    profile.default_budget_paise = data.default_budget * 100 if data.default_budget else None

    # Keep rows that are still wanted: replacing them would insert a duplicate key.
    wanted = {Allergen(label) for label in data.allergens}
    kept = [row for row in profile.allergens if row.allergen in wanted]
    new = wanted - {row.allergen for row in kept}
    profile.allergens = kept + [ProfileAllergen(allergen=allergen) for allergen in new]


def _to_output(profile: Profile) -> ProfileOutput:
    budget = profile.default_budget_paise
    return ProfileOutput(
        diet=profile.diet,
        allergens=sorted(row.allergen for row in profile.allergens),
        city=profile.city,
        address=profile.address,
        latitude=profile.latitude,
        longitude=profile.longitude,
        default_budget=budget // 100 if budget else None,
    )
