from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, enum_type


class DeliveryFeeTier(Base):
    """Delivery fee by distance. The smallest max_distance_km that covers the trip applies."""

    __tablename__ = "delivery_fee_tiers"
    __table_args__ = (
        CheckConstraint("max_distance_km > 0", name="distance_positive"),
        CheckConstraint("fee_paise >= 0", name="fee_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    max_distance_km: Mapped[Decimal] = mapped_column(Numeric(5, 2), unique=True)
    fee_paise: Mapped[int]


class DiscountType(StrEnum):
    PERCENT = "percent"
    FLAT = "flat"
    FREE_DELIVERY = "free_delivery"


class OfferScope(StrEnum):
    ALL = "all"
    RESTAURANTS = "restaurants"  # only those in offer_restaurants
    DISHES = "dishes"  # only discounts the dishes in offer_dishes


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (
        # Each discount type sets exactly the amount it needs.
        CheckConstraint(
            "(discount_type = 'percent') = (percent_off IS NOT NULL)", name="percent_when_percent"
        ),
        CheckConstraint(
            "(discount_type = 'flat') = (amount_off_paise IS NOT NULL)", name="amount_when_flat"
        ),
        CheckConstraint("percent_off BETWEEN 1 AND 100", name="percent_range"),
        CheckConstraint("amount_off_paise > 0", name="amount_positive"),
        CheckConstraint("max_discount_paise > 0", name="max_discount_positive"),
        CheckConstraint("min_order_paise >= 0", name="min_order_not_negative"),
        CheckConstraint("max_uses_per_user > 0", name="max_uses_positive"),
        CheckConstraint("code = upper(code)", name="code_uppercase"),
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str | None] = mapped_column(unique=True)  # no code means it applies automatically
    title: Mapped[str]
    discount_type: Mapped[DiscountType] = mapped_column(enum_type(DiscountType, "discount_type"))
    percent_off: Mapped[int | None] = mapped_column(SmallInteger)
    amount_off_paise: Mapped[int | None]
    max_discount_paise: Mapped[int | None]  # "50% off up to ₹100"
    # Compared with the whole cart's item total, before discounts and delivery.
    min_order_paise: Mapped[int] = mapped_column(server_default=text("0"))
    scope: Mapped[OfferScope] = mapped_column(enum_type(OfferScope, "scope"))
    max_uses_per_user: Mapped[int | None]
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime | None]


class OfferRestaurant(Base):
    __tablename__ = "offer_restaurants"

    offer_id: Mapped[int] = mapped_column(
        ForeignKey("offers.id", ondelete="CASCADE"), primary_key=True
    )
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class OfferDish(Base):
    __tablename__ = "offer_dishes"

    offer_id: Mapped[int] = mapped_column(
        ForeignKey("offers.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[int] = mapped_column(
        ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True, index=True
    )
