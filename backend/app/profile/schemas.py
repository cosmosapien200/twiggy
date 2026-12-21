from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from app.safety.allergens import parse_allergens
from app.safety.types import Allergen, Diet


def _normalise_allergens(labels: list[str]) -> list[str]:
    return sorted(parse_allergens(labels))


# Whole rupees. The upper limit keeps the paise value within the database column.
BudgetRupees = Annotated[int, Field(gt=0, le=1_000_000)]
AllergenLabels = Annotated[
    list[Annotated[str, StringConstraints(max_length=50)]],
    Field(max_length=50),
    AfterValidator(_normalise_allergens),
]
CityName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ProfileInput(BaseModel):
    diet: Diet
    # Required, so nobody skips the question by accident. Send [] for none.
    allergens: AllergenLabels
    city: CityName
    address: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
        | None
    ) = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    default_budget: BudgetRupees | None = None

    @model_validator(mode="after")
    def coordinates_come_together(self) -> Self:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Send both latitude and longitude, or neither")
        return self


class ProfileOutput(BaseModel):
    diet: Diet
    allergens: list[Allergen]
    city: str
    address: str | None
    latitude: float | None
    longitude: float | None
    default_budget: int | None  # whole rupees
