from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.auth.models import UserKind
from app.profile.schemas import AllergenLabels, BudgetRupees, CityName, ProfileInput
from app.safety.types import Diet

Email = Annotated[EmailStr, AfterValidator(str.lower)]


class SignupInput(BaseModel):
    email: Email
    password: str = Field(min_length=8, max_length=128)
    profile: ProfileInput


class LoginInput(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class GuestInput(BaseModel):
    profile: ProfileInput


class EvalProfile(BaseModel):
    """The contest's contract for POST /api/eval/token."""

    diet: Diet
    allergens: AllergenLabels = []
    city: CityName
    budget: BudgetRupees | None = None


class TokenOutput(BaseModel):
    token: str
    expires_at: datetime


class EvalTokenOutput(BaseModel):
    token: str


class UserOutput(BaseModel):
    id: UUID
    kind: UserKind
    email: str | None
