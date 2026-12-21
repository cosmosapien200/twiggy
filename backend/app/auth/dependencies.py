from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth import service
from app.auth.models import User
from app.core.dependencies import Session
from app.core.errors import NotAuthenticatedError

_bearer = HTTPBearer(auto_error=False)


async def get_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None:
        raise NotAuthenticatedError("Log in to continue")
    return credentials.credentials


CurrentToken = Annotated[str, Depends(get_token)]


async def get_current_user(token: CurrentToken, session: Session) -> User:
    return await service.authenticate(session, token)


CurrentUser = Annotated[User, Depends(get_current_user)]
