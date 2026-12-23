from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.profile.schemas import AllergenLabels
from app.safety.types import Allergen, Diet, FoodType

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
SpiceLevel = Annotated[int, Field(ge=0, le=5)]


class SortBy(StrEnum):
    RATING = "rating"
    ETA = "eta"
    PRICE = "price"
    DISTANCE = "distance"


class SearchInput(BaseModel):
    query: SearchText | None = Field(None, description="Part of a dish or restaurant name")
    dish: SearchText | None = Field(None, description="Part of a dish name, such as a dish type")
    cuisine: SearchText | None = None
    veg_only: bool = False
    jain_only: bool = False
    diet: Diet | None = Field(
        None,
        description="Only dishes that fit this diet. If it is looser than the profile's, dishes "
        "outside the user's own diet are found too, with the reason they are unsafe",
    )
    avoid_allergens: AllergenLabels = Field(
        [], description="Allergens to avoid for this search, on top of the ones in the profile"
    )
    min_rating: float | None = Field(None, ge=0, le=5, description="The restaurant's rating")
    min_spice: SpiceLevel | None = Field(None, description="0 is not spicy, 5 is hottest")
    max_spice: SpiceLevel | None = None
    max_total: int | None = Field(
        None,
        gt=0,
        le=1_000_000,
        description="Most to pay in rupees for one portion, with delivery and automatic offers",
    )
    max_eta_minutes: int | None = Field(None, gt=0, le=1000)
    include_closed: bool = False
    include_unsafe: bool = Field(
        False, description="Also find dishes that aren't safe for this user, with the reason"
    )
    sort_by: SortBy = SortBy.RATING
    limit: int = Field(10, ge=1, le=50)

    @model_validator(mode="after")
    def spice_range_makes_sense(self) -> Self:
        if self.min_spice is not None and self.max_spice is not None:
            if self.min_spice > self.max_spice:
                raise ValueError("min_spice can't be more than max_spice")
        return self


class RestaurantSummary(BaseModel):
    id: str
    name: str
    description: str | None
    city: str
    area: str | None
    cuisine: str
    price_band: int | None  # 1 is cheapest, 4 is priciest
    rating: float | None
    is_open: bool  # if false, it takes no orders
    open_hours: str | None = Field(
        description='Indian time, such as "10:00-23:00". Only for display: is_open decides'
    )
    distance_km: float
    delivery_fee: float | None  # rupees; null means too far to deliver


class DishOutput(BaseModel):
    id: str
    name: str
    description: str | None
    cuisine: str
    food_type: FoodType
    is_jain: bool
    allergens: list[Allergen]
    allergens_known: bool
    spice_level: int | None
    price: float  # rupees
    rating: float | None
    eta_minutes: int
    unsafe_reason: str | None  # null means it is safe for this user


class FoundDish(DishOutput):
    total: float  # one portion, with delivery and automatic offers


class SearchResult(BaseModel):
    restaurant: RestaurantSummary
    dishes: list[FoundDish]
    matching_dishes: int  # may be more than are listed
    from_price: float  # the cheapest matching dish, in rupees
    from_minutes: int  # the fastest matching dish


class SearchOutput(BaseModel):
    results: list[SearchResult]
    matching_restaurants: int
    hidden_unsafe: int  # dishes that matched, but were left out as unsafe for this user
    hidden_reasons: list[str]  # why, without repeats


class DishType(BaseModel):
    """A kind of dish people crave, such as "Dosa". Its name works as the search's `dish`."""

    name: str
    restaurants: int  # open ones that deliver it to this user, safely


class MenuOutput(BaseModel):
    restaurant: RestaurantSummary
    dishes: list[DishOutput]
