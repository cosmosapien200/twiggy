from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from math import inf

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import Restaurant
from app.core.errors import InvalidInputError
from app.locations.distance import Point, road_distance_km, travel_minutes
from app.pricing.models import (
    DeliveryFeeTier,
    DiscountType,
    Offer,
    OfferDish,
    OfferRestaurant,
    OfferScope,
)

# Off for now, see decision 26. While off, no coupon is listed or accepted. Automatic offers, which
# need no code, aren't affected.
COUPONS_ENABLED = False


@dataclass(frozen=True)
class Delivery:
    distance_km: float
    travel_minutes: int
    fee_paise: int | None  # None means too far to deliver


@dataclass(frozen=True)
class Line:
    dish_id: str
    unit_price_paise: int
    quantity: int

    @property
    def total_paise(self) -> int:
        return self.unit_price_paise * self.quantity


@dataclass(frozen=True)
class OfferRule:
    """An offer with the restaurants or dishes it is limited to."""

    offer: Offer
    restaurant_ids: frozenset[str]
    dish_ids: frozenset[str]


@dataclass(frozen=True)
class Bill:
    item_total_paise: int
    delivery_fee_paise: int
    discount_paise: int
    offer: Offer | None

    @property
    def total_paise(self) -> int:
        return self.item_total_paise + self.delivery_fee_paise - self.discount_paise


async def load_fee_tiers(session: AsyncSession) -> list[DeliveryFeeTier]:
    query = select(DeliveryFeeTier).order_by(DeliveryFeeTier.max_distance_km)
    return list(await session.scalars(query))


def plan_delivery(
    tiers: Sequence[DeliveryFeeTier], restaurant: Restaurant, destination: Point
) -> Delivery:
    start = Point(restaurant.latitude, restaurant.longitude)
    distance = road_distance_km(start, destination)
    fee = next((tier.fee_paise for tier in tiers if distance <= tier.max_distance_km), None)
    return Delivery(distance, travel_minutes(distance), fee)


async def load_automatic_offers(session: AsyncSession, now: datetime) -> list[OfferRule]:
    offers = await session.scalars(select(Offer).where(Offer.code.is_(None), *_is_running(now)))
    return await _with_limits(session, list(offers))


async def load_coupons(session: AsyncSession, now: datetime) -> list[OfferRule]:
    if not COUPONS_ENABLED:
        return []
    offers = await session.scalars(select(Offer).where(Offer.code.is_not(None), *_is_running(now)))
    return await _with_limits(session, list(offers))


async def find_coupon(session: AsyncSession, code: str, now: datetime) -> OfferRule:
    if not COUPONS_ENABLED:
        raise InvalidInputError("Coupons aren't available right now")
    offer = await session.scalar(
        select(Offer).where(Offer.code == code.strip().upper(), *_is_running(now))
    )
    if offer is None:
        raise InvalidInputError(f"Coupon {code!r} doesn't exist or has expired")
    return (await _with_limits(session, [offer]))[0]


async def get_offer_titles(session: AsyncSession, ids: Collection[int]) -> dict[int, str]:
    rows = await session.execute(select(Offer.id, Offer.title).where(Offer.id.in_(ids)))
    return {offer_id: title for offer_id, title in rows}


def make_bill(
    lines: Sequence[Line], restaurant_id: str, fee_paise: int, rules: Sequence[OfferRule]
) -> Bill:
    """Work out the bill, using whichever offer saves the most."""
    best: OfferRule | None = None
    best_discount = 0
    for rule in rules:
        if why_not_applicable(rule, lines, restaurant_id) is None:
            discount = _discount(rule, lines, fee_paise)
            if discount > best_discount:
                best, best_discount = rule, discount
    return Bill(
        item_total_paise=sum(line.total_paise for line in lines),
        delivery_fee_paise=fee_paise,
        discount_paise=best_discount,
        offer=best.offer if best else None,
    )


def why_not_applicable(rule: OfferRule, lines: Sequence[Line], restaurant_id: str) -> str | None:
    offer = rule.offer
    if offer.scope == OfferScope.RESTAURANTS and restaurant_id not in rule.restaurant_ids:
        return "It isn't valid at this restaurant"
    if offer.scope == OfferScope.DISHES and not _discounted_lines(rule, lines):
        return "It isn't valid for the dishes in your cart"
    missing = offer.min_order_paise - sum(line.total_paise for line in lines)
    if missing > 0:
        return f"Add ₹{missing / 100:g} more to use it"
    return None


def _is_running(now: datetime) -> tuple:
    return (
        Offer.is_active,
        Offer.starts_at <= now,
        (Offer.ends_at.is_(None)) | (Offer.ends_at > now),
    )


async def _with_limits(session: AsyncSession, offers: list[Offer]) -> list[OfferRule]:
    ids = [offer.id for offer in offers]
    restaurants = list(
        await session.scalars(select(OfferRestaurant).where(OfferRestaurant.offer_id.in_(ids)))
    )
    dishes = list(await session.scalars(select(OfferDish).where(OfferDish.offer_id.in_(ids))))
    return [
        OfferRule(
            offer=offer,
            restaurant_ids=frozenset(
                row.restaurant_id for row in restaurants if row.offer_id == offer.id
            ),
            dish_ids=frozenset(row.dish_id for row in dishes if row.offer_id == offer.id),
        )
        for offer in offers
    ]


def _discounted_lines(rule: OfferRule, lines: Sequence[Line]) -> list[Line]:
    if rule.offer.scope == OfferScope.DISHES:
        return [line for line in lines if line.dish_id in rule.dish_ids]
    return list(lines)


def _discount(rule: OfferRule, lines: Sequence[Line], fee_paise: int) -> int:
    offer = rule.offer
    discounted = sum(line.total_paise for line in _discounted_lines(rule, lines))
    if offer.discount_type == DiscountType.FREE_DELIVERY:
        amount = fee_paise
    elif offer.discount_type == DiscountType.PERCENT:
        amount = discounted * (offer.percent_off or 0) // 100
    else:
        amount = min(offer.amount_off_paise or 0, discounted)
    return int(min(amount, offer.max_discount_paise or inf))
