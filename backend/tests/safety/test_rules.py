import pytest

from app.safety.rules import why_unsafe
from app.safety.types import Allergen, Diet, FoodType


def check(diet="nonveg", avoid=(), food_type="veg", is_jain=False, allergens=(), known=True):
    return why_unsafe(
        diet=Diet(diet),
        avoid=[Allergen(label) for label in avoid],
        food_type=FoodType(food_type),
        is_jain=is_jain,
        allergens=[Allergen(label) for label in allergens],
        allergens_known=known,
    )


@pytest.mark.parametrize(
    ("diet", "allowed"),
    [
        ("jain", {"jain"}),
        ("veg", {"jain", "veg"}),
        ("eggetarian", {"jain", "veg", "egg"}),
        ("nonveg", {"jain", "veg", "egg", "nonveg"}),
    ],
)
def test_each_diet_allows_exactly_these_foods(diet, allowed):
    foods = {
        "jain": {"food_type": "veg", "is_jain": True},
        "veg": {"food_type": "veg"},
        "egg": {"food_type": "egg"},
        "nonveg": {"food_type": "nonveg"},
    }
    assert {name for name, food in foods.items() if check(diet, **food) is None} == allowed


def test_dish_with_the_users_allergen_is_unsafe():
    assert "peanut" in check(avoid=["peanut", "soy"], allergens=["dairy", "peanut"])


def test_dish_with_other_allergens_is_fine():
    assert check(avoid=["peanut"], allergens=["dairy"]) is None


def test_unknown_allergens_are_unsafe_only_for_people_with_allergies():
    assert check(avoid=["peanut"], known=False) is not None
    assert check(avoid=[], known=False) is None


def test_egg_dish_is_unsafe_with_an_egg_allergy_even_if_not_listed():
    assert check(avoid=["egg"], food_type="egg", allergens=[]) is not None
