import pytest
from sqlalchemy import text

from app.core import db
from tests.conftest import open_session
from tests.helpers import make_dish, make_restaurant, new_user, save

REQUIRED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@pytest.fixture
def use_test_database(connection, monkeypatch):
    monkeypatch.setattr(db, "SessionLocal", lambda: open_session(connection))


@pytest.mark.parametrize(
    "header", [None, "Bearer", "Bearer ", "Bearer twg_wrong", "Basic abc", "twg_wrong"]
)
async def test_a_valid_token_is_required(client, use_test_database, header):
    headers = {"Authorization": header} if header else {}
    for method in ("GET", "POST", "DELETE"):
        response = await client.request(method, "/mcp", headers=headers, json={})
        assert response.status_code == 401
        # No link to an OAuth login, or clients would try it instead of using their token.
        assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_logged_out_and_expired_tokens_stop_working(client, session, use_test_database):
    logged_out, expired = await new_user(client), await new_user(client)
    await client.post("/api/auth/logout", headers=logged_out)
    assert (await client.post("/mcp", headers=logged_out, json={})).status_code == 401
    await session.execute(text("UPDATE auth_tokens SET expires_at = now() - interval '1 second'"))
    await session.commit()
    assert (await client.post("/mcp", headers=expired, json={})).status_code == 401


async def test_a_slash_at_the_end_is_not_redirected(client):
    # 401 means it reached the endpoint. A redirect would be 307.
    assert (await client.post("/mcp/", json={})).status_code == 401


async def test_unknown_addresses_are_still_not_found(client):
    assert (await client.get("/api/nothing-here")).status_code == 404


async def test_every_tool_describes_its_input_and_output(client, open_agent):
    async with open_agent(await new_user(client)) as agent:
        tools = {tool.name: tool for tool in (await agent.client.list_tools()).tools}
    assert set(tools) == REQUIRED_TOOLS | {"update_cart_item", "set_budget", "list_orders"}
    for tool in tools.values():
        assert tool.description
        assert tool.input_schema["type"] == tool.output_schema["type"] == "object"
        assert "ctx" not in tool.input_schema["properties"]
    assert tools["place_order"].input_schema["required"] == ["confirmation_id"]
    # Agents must have no way to accept a safety warning for the user.
    assert "warning" not in str([tool.input_schema for tool in tools.values()])


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_old_and_new_clients_can_order(client, session, fees, open_agent, mode):
    await save(session, make_restaurant(dishes=[make_dish(name="Paneer Biryani")]))
    async with open_agent(await new_user(client), mode=mode) as agent:
        found = await agent("search_restaurants", dish="biryani")
        dish_id = found["results"][0]["dishes"][0]["dish_id"]
        await agent("add_to_cart", dish_id=dish_id)
        await agent("update_cart_item", dish_id=dish_id, quantity=2)
        shown = await agent("preview_order")
        assert shown["bill"]["total"] == 420
        assert shown["delivery_address"] == "Bengaluru"
        order = await agent("place_order", confirmation_id=shown["confirmation_id"])
        assert (order["status"], order["bill"]) == ("PLACED", shown["bill"])
        assert (await agent("view_cart"))["items"] == []
        assert (await agent("track_order"))["order_id"] == order["order_id"]
        cancelled = await agent("cancel_order", order_id=order["order_id"])
        assert cancelled["status"] == "CANCELLED"


async def test_unexpected_errors_are_not_shown_to_agents(client, open_agent, monkeypatch):
    async def fail(*args):
        raise RuntimeError("password=hunter2")

    monkeypatch.setattr("app.mcp.tools.cart.get_carts", fail)
    async with open_agent(await new_user(client)) as agent:
        result = await agent.client.call_tool("view_cart", {})
    assert result.is_error
    assert "hunter2" not in str(result)
