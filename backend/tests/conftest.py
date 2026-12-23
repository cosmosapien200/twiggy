from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core import clock
from app.core.config import settings
from app.core.db import get_session
from app.main import api
from app.models import DeliveryFeeTier

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


@pytest.fixture(scope="session")
def database_url() -> str:
    """Rebuild the test database from the migrations."""
    url = settings.test_database_url
    # This wipes the database, so refuse anything not clearly meant for tests.
    if not url or not (make_url(url).database or "").endswith("_test"):
        pytest.exit("TEST_DATABASE_URL must point to a database whose name ends in _test")

    config = Config(toml_file=PYPROJECT)
    config.attributes["database_url"] = url
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    command.check(config)  # fails if the models have changes with no migration
    return url


@pytest.fixture
async def connection(database_url: str) -> AsyncIterator[AsyncConnection]:
    """A connection whose changes are all undone after the test."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        yield connection
        await transaction.rollback()
    await engine.dispose()


def open_session(connection: AsyncConnection) -> AsyncSession:
    return AsyncSession(
        connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )


@pytest.fixture
async def session(connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with open_session(connection) as session:
        yield session


@pytest.fixture
async def client(connection: AsyncConnection) -> AsyncIterator[AsyncClient]:
    """Calls the API. Each request gets its own session, as in the real app."""

    async def get_test_session() -> AsyncIterator[AsyncSession]:
        async with open_session(connection) as session:
            yield session

    api.dependency_overrides[get_session] = get_test_session
    async with AsyncClient(transport=ASGITransport(api), base_url="http://test") as client:
        yield client
    api.dependency_overrides.clear()


@pytest.fixture
async def committing_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    """For tests that need separate connections, which only see each other's committed changes.

    Nothing is undone automatically, so the tables are emptied afterwards. Cities are kept, because
    a migration adds them.
    """
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        yield engine
    finally:
        async with engine.begin() as connection:
            await connection.execute(
                text("TRUNCATE users, restaurants, offers, delivery_fee_tiers CASCADE")
            )
        await engine.dispose()


@pytest.fixture
async def concurrent_client(committing_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """Calls the API with a separate database connection for each request, as in the real app."""
    make_session = async_sessionmaker(committing_engine, expire_on_commit=False)

    async def get_test_session() -> AsyncIterator[AsyncSession]:
        async with make_session() as session:
            yield session

    api.dependency_overrides[get_session] = get_test_session
    async with AsyncClient(transport=ASGITransport(api), base_url="http://test") as client:
        yield client
    api.dependency_overrides.clear()


class FakeClock:
    """Noon in India on 21 December 2026, until a test moves it."""

    def __init__(self) -> None:
        self.time = datetime(2026, 12, 21, 12, 0, tzinfo=clock.IST)

    def advance(self, **duration: int) -> None:
        self.time += timedelta(**duration)


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake = FakeClock()
    monkeypatch.setattr(clock, "now", lambda: fake.time)
    return fake


@pytest.fixture
def coupons_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Coupons are switched off in the app. This keeps their code tested until they come back."""
    monkeypatch.setattr("app.pricing.service.COUPONS_ENABLED", True)


@pytest.fixture
async def fees(session: AsyncSession) -> None:
    """₹20 up to 2 km, ₹40 up to 10 km, and no delivery beyond that."""
    session.add_all(
        [
            DeliveryFeeTier(max_distance_km=2, fee_paise=2000),
            DeliveryFeeTier(max_distance_km=10, fee_paise=4000),
        ]
    )
    await session.commit()
