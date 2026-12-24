from datetime import time
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, enum_type
from app.safety.types import Allergen, FoodType


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        CheckConstraint("price_band BETWEEN 1 AND 4", name="price_band_range"),
        CheckConstraint("(opens_at IS NULL) = (closes_at IS NULL)", name="hours_both_or_neither"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)  # the dataset's id, such as "R001"
    name: Mapped[str]
    # Untrusted text: some contain prompt injections. Agents only get it from clean_description.
    description: Mapped[str | None]
    city: Mapped[str] = mapped_column(ForeignKey("cities.name"), index=True)
    area: Mapped[str | None]
    cuisine: Mapped[str]
    price_band: Mapped[int | None] = mapped_column(SmallInteger)  # 1 = cheapest, 4 = priciest
    latitude: Mapped[float]
    longitude: Mapped[float]
    rating: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))
    is_open: Mapped[bool] = mapped_column(
        server_default=text("true")
    )  # if false, it takes no orders
    opens_at: Mapped[time | None]  # IST, only for display
    closes_at: Mapped[time | None]

    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("price_paise > 0", name="price_positive"),
        CheckConstraint("prep_minutes >= 0", name="prep_not_negative"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_range"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("NOT is_jain OR food_type = 'veg'", name="jain_is_veg"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)  # the dataset's id, such as "D0001"
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str]
    description: Mapped[str | None]  # untrusted text, like the restaurant's
    cuisine: Mapped[str | None]  # only set if it differs from the restaurant's
    food_type: Mapped[FoodType] = mapped_column(enum_type(FoodType, "food_type"))
    is_jain: Mapped[bool] = mapped_column(server_default=text("false"))
    # False means the allergen list may be incomplete: unsafe for anyone with allergies.
    allergens_known: Mapped[bool] = mapped_column(server_default=text("false"))
    spice_level: Mapped[int | None] = mapped_column(SmallInteger)  # 0 = not spicy, 5 = hottest
    price_paise: Mapped[int] = mapped_column(index=True)
    prep_minutes: Mapped[int]
    rating: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))
    is_available: Mapped[bool] = mapped_column(server_default=text("true"))

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")
    allergens: Mapped[list["DishAllergen"]] = relationship(cascade="all, delete-orphan")


class DishAllergen(Base):
    __tablename__ = "dish_allergens"

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True
    )
    allergen: Mapped[Allergen] = mapped_column(enum_type(Allergen, "allergen"), primary_key=True)
