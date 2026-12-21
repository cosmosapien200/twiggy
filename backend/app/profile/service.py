from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.locations.service import find_city
from app.profile.models import Profile, ProfileAllergen
from app.profile.schemas import ProfileInput, ProfileOutput
from app.safety.types import Allergen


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
