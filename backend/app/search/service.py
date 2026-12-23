from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import replace
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import Dish, Restaurant
from app.catalog.service import (
    DishFilter,
    cuisine_of,
    find_dishes,
    get_restaurant_with_menu,
    is_allergen_safe,
    open_hours,
    unsafe_reason,
)
from app.core import clock
from app.core.money import rupees
from app.pricing.models import DeliveryFeeTier
from app.pricing.service import (
    Delivery,
    Line,
    load_automatic_offers,
    load_fee_tiers,
    make_bill,
    plan_delivery,
)
from app.profile.service import Customer, get_customer
from app.search.schemas import (
    DishOutput,
    DishType,
    FoundDish,
    MenuOutput,
    RestaurantSummary,
    SearchInput,
    SearchOutput,
    SearchResult,
    SortBy,
)

DISHES_PER_RESTAURANT = 5

# Shown as pictures on the home page, in this order. Each is matched against dish names.
DISH_TYPES = (
    "Biryani",
    "Dosa",
    "Paneer",
    "Noodles",
    "Pani Puri",
    "Butter Chicken",
    "Fried Rice",
    "Idli",
    "Kathi Roll",
    "Chole Bhature",
    "Vada Pav",
    "Manchurian",
    "Thali",
    "Pav Bhaji",
    "Paratha",
    "Fish Fry",
    "Dal Makhani",
    "Salad",
    "Medu Vada",
    "Prawn Curry",
    "Bhel Puri",
    "Khichdi",
    "Rogan Josh",
    "Crab Masala",
    "Gulab Jamun",
    "Brownie",
    "Rasmalai",
)


async def search(
    session: AsyncSession, user_id: UUID, wanted: SearchInput, *, allow_unsafe: bool = False
) -> SearchOutput:
    """Find dishes this user can order, grouped by restaurant.

    Only the web app may set allow_unsafe. Without it, nothing unsafe is ever found, whatever
    include_unsafe or diet say.
    """
    now = clock.now()
    customer = await get_customer(session, user_id)
    # This can only add to the profile's allergens, never replace them.
    customer = replace(customer, allergens=customer.allergens | set(wanted.avoid_allergens))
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
            dish=wanted.dish,
            cuisine=wanted.cuisine,
            veg_only=wanted.veg_only,
            jain_only=wanted.jain_only,
            min_rating=wanted.min_rating,
            min_spice=wanted.min_spice,
            max_spice=wanted.max_spice,
        ),
    )

    restaurants: dict[str, Restaurant] = {}
    deliveries: dict[str, Delivery] = {}
    found: dict[str, list[FoundDish]] = defaultdict(list)
    include_unsafe = allow_unsafe and wanted.include_unsafe
    hidden: list[str] = []  # why each unsafe match was left out
    for dish, delivery, reason in _deliverable(
        dishes,
        tiers,
        customer,
        include_closed=wanted.include_closed,
        include_unsafe=True,
    ):
        if wanted.diet and unsafe_reason(dish, wanted.diet, frozenset()):
            continue
        restaurant = dish.restaurant
        eta = dish.prep_minutes + delivery.travel_minutes
        if wanted.max_eta_minutes is not None and eta > wanted.max_eta_minutes:
            continue
        line = Line(dish.id, dish.price_paise, quantity=1)
        total = make_bill([line], restaurant.id, delivery.fee_paise, offers).total_paise
        if wanted.max_total is not None and total > wanted.max_total * 100:
            continue
        # Choosing a looser diet in the web app asks for exactly these, but never for allergens.
        asked_for = allow_unsafe and wanted.diet and is_allergen_safe(dish, customer.allergens)
        if reason and not include_unsafe and not asked_for:
            hidden.append(reason)
            continue
        restaurants[restaurant.id] = restaurant
        deliveries[restaurant.id] = delivery
        found[restaurant.id].append(FoundDish(**_describe(dish, eta, reason), total=rupees(total)))

    results = [
        SearchResult(
            restaurant=_summarise(
                restaurants[restaurant_id],
                deliveries[restaurant_id],
            ),
            dishes=sorted(matches, key=lambda dish: _dish_order(dish, wanted.sort_by))[
                :DISHES_PER_RESTAURANT
            ],
            matching_dishes=len(matches),
            from_price=min(dish.price for dish in matches),
            from_minutes=min(dish.eta_minutes for dish in matches),
        )
        for restaurant_id, matches in found.items()
    ]
    results.sort(key=lambda result: _result_order(result, wanted.sort_by))
    return SearchOutput(
        results=results[: wanted.limit],
        matching_restaurants=len(results),
        hidden_unsafe=len(hidden),
        hidden_reasons=sorted(set(hidden)),
    )


async def list_dish_types(session: AsyncSession, user_id: UUID) -> list[DishType]:
    """The dish types this user could order right now, so none of them leads to an empty page."""
    customer = await get_customer(session, user_id)
    dishes = await find_dishes(session, customer.city, DishFilter())
    sellers: dict[str, set[str]] = {name: set() for name in DISH_TYPES}
    for dish, _, _ in _deliverable(dishes, await load_fee_tiers(session), customer):
        for name in DISH_TYPES:
            if name.lower() in dish.name.lower():
                sellers[name].add(dish.restaurant.id)
    return [DishType(name=name, restaurants=len(ids)) for name, ids in sellers.items() if ids]


async def get_menu(session: AsyncSession, user_id: UUID, restaurant_id: str) -> MenuOutput:
    """Return the full menu, marking the dishes that aren't safe for this user."""
    customer = await get_customer(session, user_id)
    restaurant = await get_restaurant_with_menu(session, restaurant_id)
    delivery = plan_delivery(await load_fee_tiers(session), restaurant, customer.location)
    return MenuOutput(
        restaurant=_summarise(restaurant, delivery),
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


def _deliverable(
    dishes: Iterable[Dish],
    tiers: Sequence[DeliveryFeeTier],
    customer: Customer,
    *,
    include_closed: bool = False,
    include_unsafe: bool = False,
) -> Iterator[tuple[Dish, Delivery, str | None]]:
    """The dishes this customer can order, with their delivery and why they are unsafe, if so."""
    deliveries: dict[str, Delivery] = {}
    for dish in dishes:
        restaurant = dish.restaurant
        if restaurant.id not in deliveries:
            deliveries[restaurant.id] = plan_delivery(tiers, restaurant, customer.location)
        delivery = deliveries[restaurant.id]
        if delivery.fee_paise is None or not (include_closed or restaurant.is_open):
            continue
        reason = unsafe_reason(dish, customer.diet, customer.allergens)
        if reason is None or include_unsafe:
            yield dish, delivery, reason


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
    if sort_by == SortBy.DISTANCE:
        return (result.restaurant.distance_km, rating, result.restaurant.id)
    return (rating, result.restaurant.id)


def _summarise(restaurant: Restaurant, delivery: Delivery) -> RestaurantSummary:
    return RestaurantSummary(
        id=restaurant.id,
        name=restaurant.name,
        description=restaurant.description,
        city=restaurant.city,
        area=restaurant.area,
        cuisine=restaurant.cuisine,
        price_band=restaurant.price_band,
        rating=restaurant.rating,
        is_open=restaurant.is_open,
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
