import pytest

from app.core import db
from app.orders import service
from tests.conftest import open_session
from tests.genie.conftest import read_events
from tests.helpers import make_dish, make_restaurant, new_user, save

pytestmark = pytest.mark.usefixtures("fees")


@pytest.fixture
async def order(client, session, connection, fake_clock, monkeypatch):
    """A placed order. Waiting moves the clock instead of taking time."""
    monkeypatch.setattr(db, "SessionLocal", lambda: open_session(connection))
    waits = []

    async def skip(seconds: float) -> None:
        waits.append(seconds)
        fake_clock.advance(milliseconds=round(seconds * 1000))

    monkeypatch.setattr(service, "asyncio", type("FakeAsyncio", (), {"sleep": staticmethod(skip)}))
    await save(session, make_restaurant(dishes=[make_dish()]))
    user = await new_user(client)
    await client.post("/api/carts/items", json={"dish_id": "d1"}, headers=user)
    bill = (await client.post("/api/orders/preview", json={}, headers=user)).json()
    body = {"confirmation_id": bill["confirmation_id"]}
    placed = (await client.post("/api/orders", json=body, headers=user)).json()
    return placed["id"], user, waits


async def test_every_stage_is_sent_once(client, order):
    order_id, user, waits = order
    response = await client.get(f"/api/orders/{order_id}/events", headers=user)
    assert response.headers["content-type"].startswith("text/event-stream")
    assert [event["status"] for event in read_events(response.text)] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]
    assert sum(waits) == 180
    assert max(waits) <= service.WATCH_SECONDS


async def test_a_cancelled_order_ends_the_stream(client, order):
    order_id, user, _ = order
    await client.post(f"/api/orders/{order_id}/cancel", headers=user)
    response = await client.get(f"/api/orders/{order_id}/events", headers=user)
    assert [event["status"] for event in read_events(response.text)] == ["CANCELLED"]


async def test_only_the_owner_can_watch(client, order):
    order_id, _, _ = order
    stranger = await new_user(client)
    response = await client.get(f"/api/orders/{order_id}/events", headers=stranger)
    assert response.status_code == 404
