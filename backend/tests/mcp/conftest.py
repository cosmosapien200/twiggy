from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from starlette.applications import Starlette
from starlette.routing import Route

from app.core import db
from app.mcp.http import McpEndpoint
from tests.conftest import open_session
from tests.mcp.agent import Agent

OpenAgent = Callable[..., AbstractAsyncContextManager[Agent]]


@pytest.fixture
def open_agent(connection, monkeypatch) -> OpenAgent:
    monkeypatch.setattr(db, "SessionLocal", lambda: open_session(connection))

    @asynccontextmanager
    async def open_(headers: dict[str, str], **options) -> AsyncIterator[Agent]:
        endpoint = McpEndpoint()
        app = Starlette(routes=[Route("/mcp", endpoint=endpoint)])
        async with (
            endpoint.run(),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app), headers=headers) as http,
            Client(
                streamable_http_client("http://test/mcp", http_client=http), **options
            ) as client,
        ):
            yield Agent(client)

    return open_
