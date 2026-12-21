from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

import app.models  # noqa: F401  (registers every table, so foreign keys resolve)
from app.auth.dependencies import get_current_user
from app.auth.routes import public_router as public_auth_router
from app.auth.routes import router as auth_router
from app.cart.routes import router as cart_router
from app.core.errors import (
    AppError,
    ConflictError,
    InvalidInputError,
    NotAuthenticatedError,
    NotFoundError,
    UnsafeDishError,
)
from app.orders.routes import router as orders_router
from app.profile.routes import router as profile_router
from app.search.routes import router as search_router

STATUS_CODES: dict[type[AppError], int] = {
    InvalidInputError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    NotAuthenticatedError: status.HTTP_401_UNAUTHORIZED,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    UnsafeDishError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ConflictError: status.HTTP_409_CONFLICT,
}

api = FastAPI(title="Twiggy API")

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


@public.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Doesn't touch the database, so uptime checks never wake Neon."""
    return {"status": "ok"}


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
