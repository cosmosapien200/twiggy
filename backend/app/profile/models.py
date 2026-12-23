from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, enum_type
from app.safety.types import Allergen, Diet


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("default_budget_paise > 0", name="budget_positive"),
        CheckConstraint("current_budget_paise > 0", name="current_budget_positive"),
        CheckConstraint(
            "budget_raised_from_paise < current_budget_paise", name="raised_from_lower_budget"
        ),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="both_coordinates"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    diet: Mapped[Diet] = mapped_column(enum_type(Diet, "diet"))
    default_budget_paise: Mapped[int | None]
    # What the user told an agent for their next order. It replaces the default until then.
    current_budget_paise: Mapped[int | None]
    # If an agent raised the budget: the one before, so that the bill can tell the user.
    budget_raised_from_paise: Mapped[int | None]
    city: Mapped[str] = mapped_column(ForeignKey("cities.name"))
    address: Mapped[str | None]
    # The exact delivery point. NULL means use the city centre.
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]

    allergens: Mapped[list["ProfileAllergen"]] = relationship(cascade="all, delete-orphan")


class ProfileAllergen(Base):
    __tablename__ = "profile_allergens"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("profiles.user_id", ondelete="CASCADE"), primary_key=True
    )
    allergen: Mapped[Allergen] = mapped_column(enum_type(Allergen, "allergen"), primary_key=True)
