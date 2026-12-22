from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from app.auth.service import authenticate
from app.core import db
from app.core.errors import NotAuthenticatedError
from app.mcp.server import create_mcp
from app.mcp.token import find_token


class McpEndpoint:
    """Serves the MCP server at /mcp to anyone with a valid token.

    We check tokens ourselves because the SDK's own check advertises an OAuth login, which we don't
    have. Some clients then try that login and ignore the token they were given.
    """

    def __init__(self) -> None:
        self._mcp = create_mcp()
        self._app = self._mcp.streamable_http_app(
            stateless_http=True,  # nothing is kept in memory, so restarts don't break clients
            json_response=True,
            # This check only accepts localhost unless told otherwise. It protects servers that
            # trust anyone who can reach them, and every request here needs a token.
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )

    @asynccontextmanager
    async def run(self) -> AsyncIterator[None]:
        """Must be active while serving requests. Works once per McpEndpoint."""
        async with self._mcp.session_manager.run():
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            async with db.SessionLocal() as session:
                await authenticate(session, find_token(Headers(scope=scope)))
        except NotAuthenticatedError as error:
            refusal = JSONResponse(
                {"detail": error.message}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
            )
            await refusal(scope, receive, send)
            return
        await self._app(scope, receive, send)
