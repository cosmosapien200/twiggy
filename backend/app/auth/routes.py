from fastapi import APIRouter, status

from app.auth import service
from app.auth.dependencies import CurrentToken, CurrentUser
from app.auth.schemas import (
    EvalProfile,
    EvalTokenOutput,
    GuestInput,
    LoginInput,
    SignupInput,
    TokenOutput,
    UserOutput,
)
from app.core.dependencies import Session

public_router = APIRouter(tags=["auth"])
router = APIRouter(prefix="/auth", tags=["auth"])


@public_router.post("/auth/signup", status_code=status.HTTP_201_CREATED)
async def sign_up(data: SignupInput, session: Session) -> TokenOutput:
    return await service.sign_up(session, data)


@public_router.post("/auth/login")
async def log_in(data: LoginInput, session: Session) -> TokenOutput:
    return await service.log_in(session, data)


@public_router.post("/auth/guest", status_code=status.HTTP_201_CREATED)
async def create_guest(data: GuestInput, session: Session) -> TokenOutput:
    """Create a throwaway user, so visitors can try the demo without signing up."""
    return await service.create_guest(session, data.profile)


@public_router.post("/eval/token")
async def create_eval_token(data: EvalProfile, session: Session) -> EvalTokenOutput:
    """Create a fresh user with this profile. Part of the contest's test contract."""
    created = await service.create_eval_user(session, data)
    return EvalTokenOutput(token=created.token)


@router.get("/me")
async def read_current_user(user: CurrentUser) -> UserOutput:
    return UserOutput(id=user.id, kind=user.kind, email=user.email)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def log_out(token: CurrentToken, session: Session) -> None:
    await service.log_out(session, token)
