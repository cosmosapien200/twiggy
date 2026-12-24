from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.routing import Route

import app.models  # noqa: F401  (registers every table, so foreign keys resolve)
from app.auth.dependencies import get_current_user
from app.auth.routes import public_router as public_auth_router
from app.auth.routes import router as auth_router
from app.cart.routes import router as cart_router
from app.core.config import settings
from app.core.errors import (
    AppError,
    ConflictError,
    InvalidInputError,
    NotAgreedError,
    NotAuthenticatedError,
    NotFoundError,
    TooManyRequestsError,
    UnavailableError,
    UnsafeDishError,
)
from app.genie.routes import router as genie_router
from app.mcp.http import McpEndpoint
from app.orders.routes import router as orders_router
from app.profile.routes import router as profile_router
from app.search.routes import router as search_router

STATUS_CODES: dict[type[AppError], int] = {
    InvalidInputError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    NotAuthenticatedError: status.HTTP_401_UNAUTHORIZED,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    UnsafeDishError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ConflictError: status.HTTP_409_CONFLICT,
    NotAgreedError: status.HTTP_409_CONFLICT,
    TooManyRequestsError: status.HTTP_429_TOO_MANY_REQUESTS,
    UnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
}

# An easter egg for anyone who opens the backend's own address.
TEAM_PICTURE = Path(__file__).parent / "static" / "team.webp"
ROOT_PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Twiggy backend</title>
<body style="font: 1.25rem system-ui; text-align: center; padding: 10vh 1rem">
<p>Twiggy backend dancing here.......</p>
<img src="/team.webp" width="470" height="360" style="max-width: 100%; height: auto"
     alt="Frontend, Backend and Genie walk off, and Genie eats a plate of tokens">
<p><span style="display: inline-flex; align-items: center; gap: .6rem; padding: .6rem 1.2rem;
  border-radius: 999px; background: #3b1a12; color: #ffc52e;
  font: 600 1.1rem ui-monospace, monospace; letter-spacing: .12em">
<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
  stroke-width="2.5" aria-hidden="true"><circle cx="6" cy="5" r="3"/><circle cx="6" cy="19" r="3"/>
  <circle cx="18" cy="8" r="3"/><path d="M6 8v8M18 11c0 4-6 3-10 5"/></svg>
<span title="The commit this was built from">COMMIT</span></span></p>
</body>
</html>
"""

mcp_endpoint = McpEndpoint()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with mcp_endpoint.run():
        yield


api = FastAPI(title="Twiggy API", lifespan=lifespan)
api.state.mcp_app = mcp_endpoint  # Genie uses the same tools as other agents, through this

# Anyone can call these.
public = APIRouter(prefix="/api")
public.include_router(public_auth_router)

# Everything added here requires login, even if a route forgets to ask for the user.
private = APIRouter(prefix="/api", dependencies=[Depends(get_current_user)])
private.include_router(auth_router)
private.include_router(profile_router)
private.include_router(search_router)
private.include_router(cart_router)
private.include_router(orders_router)
private.include_router(genie_router)


@public.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Doesn't touch the database, so uptime checks never wake Neon."""
    return {"status": "ok"}


@api.get("/", include_in_schema=False)
async def root() -> HTMLResponse:
    return HTMLResponse(ROOT_PAGE.replace("COMMIT", escape(settings.git_commit[:7])))


@api.get("/team.webp", include_in_schema=False)
async def team_picture() -> FileResponse:
    # Kept by browsers for a day, so that reloading doesn't download it again.
    # The type is given because the Docker image can't tell it from the file's name.
    return FileResponse(
        TEAM_PICTURE,
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@api.exception_handler(AppError)
async def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    status_code = STATUS_CODES[type(error)]
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    body: dict[str, str | int] = {"detail": error.message}
    if isinstance(error, UnsafeDishError):
        body |= {"dish_id": error.dish_id, "warning": error.warning}
    return JSONResponse(body, status_code=status_code, headers=headers)


@api.exception_handler(RequestValidationError)
async def handle_invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    """Like FastAPI's default, but without repeating the input, which may hold a password."""
    details = [{key: item[key] for key in ("type", "loc", "msg")} for item in error.errors()]
    return JSONResponse({"detail": details}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


api.include_router(public)
api.include_router(private)
# One exact route. Mounting it, as the SDK suggests, would also catch every unknown address.
# With the slash too: a redirect would make some clients drop their token or switch to http.
api.router.routes += [Route(path, endpoint=mcp_endpoint) for path in ("/mcp", "/mcp/")]
