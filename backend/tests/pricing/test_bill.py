import pytest

from app.models import Offer
from app.pricing.service import Line, OfferRule, make_bill

FEE = 4000
LINES = [Line(dish_id=1, unit_price_paise=20000, quantity=2), Line(2, 10000, 1)]  # ₹500


def rule(discount_type, *, restaurants=(), dishes=(), min_order=0, **amounts) -> OfferRule:
    scope = "restaurants" if restaurants else "dishes" if dishes else "all"
    offer = Offer(
        title=discount_type,
        discount_type=discount_type,
        scope=scope,
        min_order_paise=min_order,
        **amounts,
    )
    return OfferRule(offer, frozenset(restaurants), frozenset(dishes))


def discount(*rules) -> int:
    return make_bill(LINES, restaurant_id=7, fee_paise=FEE, rules=rules).discount_paise


def test_bill_without_offers():
    bill = make_bill(LINES, restaurant_id=7, fee_paise=FEE, rules=[])
    assert (bill.item_total_paise, bill.discount_paise, bill.total_paise) == (50000, 0, 54000)


@pytest.mark.parametrize(
    ("offer", "expected"),
    [
        (rule("percent", percent_off=10), 5000),
        (rule("percent", percent_off=50, max_discount_paise=10000), 10000),
        (rule("flat", amount_off_paise=7500), 7500),
        (rule("flat", amount_off_paise=90000), 50000),  # never more than the food costs
        (rule("free_delivery"), FEE),
        (rule("percent", percent_off=10, dishes=[2]), 1000),  # only dish 2 is discounted
        (rule("percent", percent_off=10, dishes=[99]), 0),
        (rule("percent", percent_off=10, restaurants=[7]), 5000),
        (rule("percent", percent_off=10, restaurants=[8]), 0),
        (rule("percent", percent_off=10, min_order=50000), 5000),
        (rule("percent", percent_off=10, min_order=50001), 0),
    ],
)
def test_discounts(offer, expected):
    assert discount(offer) == expected


def test_only_the_best_offer_applies():
    assert discount(rule("free_delivery"), rule("percent", percent_off=10)) == 5000
