from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import InvalidInputError
from app.locations.models import City

_OTHER_NAMES = {
    "bangalore": "bengaluru",
    "bombay": "mumbai",
    "calcutta": "kolkata",
    "cochin": "kochi",
    "gurgaon": "gurugram",
    "madras": "chennai",
    "new delhi": "delhi",
}


async def get_city(session: AsyncSession, name: str) -> City:
    return await session.get_one(City, name)


async def find_city(session: AsyncSession, name: str) -> City:
    wanted = " ".join(name.lower().split())
    wanted = _OTHER_NAMES.get(wanted, wanted)
    cities = (await session.scalars(select(City).order_by(City.name))).all()
    for city in cities:
        if city.name.lower() == wanted:
            return city
    supported = ", ".join(city.name for city in cities)
    raise InvalidInputError(f"We don't deliver in {name!r}. Supported cities: {supported}")
