import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import AuthToken, User, UserKind
from app.auth.schemas import EvalProfile, LoginInput, SignupInput, TokenOutput
from app.core.errors import ConflictError, NotAuthenticatedError
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)
from app.profile.schemas import ProfileInput
from app.profile.service import add_profile

TOKEN_LIFETIME = timedelta(days=30)
EVAL_TOKEN_LIFETIME = timedelta(days=60)  # the contest may test until January 31


async def sign_up(session: AsyncSession, data: SignupInput) -> TokenOutput:
    # Hashing is slow on purpose, so run it in a thread to avoid blocking other requests.
    password_hash = await asyncio.to_thread(hash_password, data.password)
    user = User(kind=UserKind.REGISTERED, email=data.email, password_hash=password_hash)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as error:
        raise ConflictError("An account with this email already exists") from error
    return await _finish_new_user(session, user, data.profile)


async def create_guest(session: AsyncSession, profile: ProfileInput) -> TokenOutput:
    return await _create_user_without_login(session, UserKind.GUEST, profile)


async def create_eval_user(session: AsyncSession, data: EvalProfile) -> TokenOutput:
    profile = ProfileInput(
        diet=data.diet,
        allergens=data.allergens,
        city=data.city,
        default_budget=data.budget,
    )
    return await _create_user_without_login(session, UserKind.EVAL, profile)


async def log_in(session: AsyncSession, data: LoginInput) -> TokenOutput:
    user = await session.scalar(select(User).where(User.email == data.email))
    password_hash = user.password_hash if user else None
    matches = await asyncio.to_thread(
        verify_password, data.password, password_hash or DUMMY_PASSWORD_HASH
    )
    if user is None or not matches:
        raise NotAuthenticatedError("Wrong email or password")
    token = _add_token(session, user)
    await session.commit()
    return token


async def log_out(session: AsyncSession, token: str) -> None:
    await session.execute(
        update(AuthToken)
        .where(AuthToken.token_hash == hash_token(token))
        .values(revoked_at=func.now())
    )
    await session.commit()


async def authenticate(session: AsyncSession, token: str) -> User:
    """Return the token's user. The web API and the MCP server both use this."""
    user = await session.scalar(
        select(User)
        .join(AuthToken, AuthToken.user_id == User.id)
        .where(
            AuthToken.token_hash == hash_token(token),
            AuthToken.revoked_at.is_(None),
            AuthToken.expires_at > datetime.now(UTC),
        )
    )
    if user is None:
        raise NotAuthenticatedError("Invalid or expired token")
    return user


async def _create_user_without_login(
    session: AsyncSession, kind: UserKind, profile: ProfileInput
) -> TokenOutput:
    user = User(kind=kind)
    session.add(user)
    await session.flush()
    return await _finish_new_user(session, user, profile)


async def _finish_new_user(session: AsyncSession, user: User, profile: ProfileInput) -> TokenOutput:
    """Save the user, profile and first token together, or none of them."""
    await add_profile(session, user.id, profile)
    lifetime = EVAL_TOKEN_LIFETIME if user.kind == UserKind.EVAL else TOKEN_LIFETIME
    token = _add_token(session, user, lifetime)
    await session.commit()
    return token


def _add_token(
    session: AsyncSession, user: User, lifetime: timedelta = TOKEN_LIFETIME
) -> TokenOutput:
    token = new_token()
    expires_at = datetime.now(UTC) + lifetime
    session.add(AuthToken(user_id=user.id, token_hash=hash_token(token), expires_at=expires_at))
    return TokenOutput(token=token, expires_at=expires_at)
