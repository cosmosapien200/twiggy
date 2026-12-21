from collections import defaultdict
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import Dish, Restaurant
from app.catalog.service import (
    DishFilter,
    cuisine_of,
    find_dishes,
    get_restaurant_with_menu,
    is_open,
    open_hours,
    unsafe_reason,
)
from app.core import clock
from app.core.money import rupees
from app.pricing.service import (
    Delivery,
    Line,
    load_automatic_offers,
    load_fee_tiers,
    make_bill,
    plan_delivery,
)
from app.profile.service import get_customer
from app.search.schemas import (
    DishOutput,
    FoundDish,
    MenuOutput,
    RestaurantSummary,
    SearchInput,
    SearchOutput,
    SearchResult,
    SortBy,
)

DISHES_PER_RESTAURANT = 5


async def search(
    session: AsyncSession, user_id: UUID, wanted: SearchInput, *, allow_unsafe: bool = False
) -> SearchOutput:
    """Find dishes this user can order, grouped by restaurant.

    Only the web app may set allow_unsafe. Without it, include_unsafe is ignored.
    """
    now = clock.now()
    customer = await get_customer(session, user_id)
    tiers = await load_fee_tiers(session)
    # Offers limited per user may already be used up, so don't promise their price here.
    offers = [
        rule
        for rule in await load_automatic_offers(session, now)
        if rule.offer.max_uses_per_user is None
    ]
    dishes = await find_dishes(
        session,
        customer.city,
        DishFilter(
            text=wanted.query,
            cuisine=wanted.cuisine,
            veg_only=wanted.veg_only,
            min_rating=wanted.min_rating,
            min_spice=wanted.min_spice,
            max_spice=wanted.max_spice,
        ),
    )

    restaurants: dict[str, Restaurant] = {}
    deliveries: dict[str, Delivery] = {}
    found: dict[str, list[FoundDish]] = defaultdict(list)
    for dish in dishes:
        restaurant = dish.restaurant
        if restaurant.id not in deliveries:
            restaurants[restaurant.id] = restaurant
            deliveries[restaurant.id] = plan_delivery(tiers, restaurant, customer.location)
        delivery = deliveries[restaurant.id]

        if delivery.fee_paise is None or not (wanted.include_closed or is_open(restaurant, now)):
            continue
        reason = unsafe_reason(dish, customer.diet, customer.allergens)
        if reason and not (allow_unsafe and wanted.include_unsafe):
            continue
        eta = dish.prep_minutes + delivery.travel_minutes
        if wanted.max_eta_minutes is not None and eta > wanted.max_eta_minutes:
            continue
        line = Line(dish.id, dish.price_paise, quantity=1)
        total = make_bill([line], restaurant.id, delivery.fee_paise, offers).total_paise
        if wanted.max_total is not None and total > wanted.max_total * 100:
            continue
        found[restaurant.id].append(FoundDish(**_describe(dish, eta, reason), total=rupees(total)))

    results = [
        SearchResult(
            restaurant=_summarise(
                restaurants[restaurant_id],
                deliveries[restaurant_id],
                is_open(restaurants[restaurant_id], now),
            ),
            dishes=sorted(matches, key=lambda dish: _dish_order(dish, wanted.sort_by))[
                :DISHES_PER_RESTAURANT
            ],
            matching_dishes=len(matches),
        )
        for restaurant_id, matches in found.items()
    ]
    results.sort(key=lambda result: _result_order(result, wanted.sort_by))
    return SearchOutput(results=results[: wanted.limit], matching_restaurants=len(results))


async def get_menu(session: AsyncSession, user_id: UUID, restaurant_id: str) -> MenuOutput:
    """Return the full menu, marking the dishes that aren't safe for this user."""
    customer = await get_customer(session, user_id)
    restaurant = await get_restaurant_with_menu(session, restaurant_id)
    delivery = plan_delivery(await load_fee_tiers(session), restaurant, customer.location)
    return MenuOutput(
        restaurant=_summarise(restaurant, delivery, is_open(restaurant, clock.now())),
        dishes=[
            DishOutput(
                **_describe(
                    dish,
                    dish.prep_minutes + delivery.travel_minutes,
                    unsafe_reason(dish, customer.diet, customer.allergens),
                )
            )
            for dish in sorted(
                restaurant.dishes, key=lambda dish: (cuisine_of(dish), dish.name, dish.id)
            )
            if dish.is_available
        ],
    )


def _dish_order(dish: FoundDish, sort_by: SortBy) -> tuple:
    rating = -(dish.rating or 0)
    if sort_by == SortBy.PRICE:
        return (dish.total, rating, dish.id)
    if sort_by == SortBy.ETA:
        return (dish.eta_minutes, rating, dish.id)
    return (rating, dish.id)


def _result_order(result: SearchResult, sort_by: SortBy) -> tuple:
    rating = -(result.restaurant.rating or 0)
    best = result.dishes[0]
    if sort_by == SortBy.PRICE:
        return (best.total, rating, result.restaurant.id)
    if sort_by == SortBy.ETA:
        return (best.eta_minutes, rating, result.restaurant.id)
    return (rating, result.restaurant.id)


def _summarise(restaurant: Restaurant, delivery: Delivery, open_now: bool) -> RestaurantSummary:
    return RestaurantSummary(
        id=restaurant.id,
        name=restaurant.name,
        description=restaurant.description,
        city=restaurant.city,
        area=restaurant.area,
        cuisine=restaurant.cuisine,
        price_band=restaurant.price_band,
        rating=restaurant.rating,
        is_open=open_now,
        open_hours=open_hours(restaurant),
        distance_km=round(delivery.distance_km, 1),
        delivery_fee=None if delivery.fee_paise is None else rupees(delivery.fee_paise),
    )


def _describe(dish: Dish, eta_minutes: int, unsafe_reason: str | None) -> dict:
    return {
        "id": dish.id,
        "name": dish.name,
        "description": dish.description,
        "cuisine": cuisine_of(dish),
        "food_type": dish.food_type,
        "is_jain": dish.is_jain,
        "allergens": sorted(row.allergen for row in dish.allergens),
        "allergens_known": dish.allergens_known,
        "spice_level": dish.spice_level,
        "price": rupees(dish.price_paise),
        "rating": dish.rating,
        "eta_minutes": eta_minutes,
        "unsafe_reason": unsafe_reason,
    }
