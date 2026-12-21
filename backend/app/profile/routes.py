from fastapi import APIRouter

from app.auth.dependencies import CurrentUser
from app.core.dependencies import Session
from app.profile import service
from app.profile.schemas import ProfileInput, ProfileOutput

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("")
async def read_profile(user: CurrentUser, session: Session) -> ProfileOutput:
    return await service.get_profile(session, user.id)


@router.put("")
async def replace_profile(data: ProfileInput, user: CurrentUser, session: Session) -> ProfileOutput:
    return await service.replace_profile(session, user.id, data)
