import pytest

from app.safety.rules import why_unsafe
from app.safety.types import Allergen, Diet, FoodType


def check(
    diet="nonveg", avoid=(), food_type="veg", is_jain=False, allergens=(), known=True, text=""
):
    return why_unsafe(
        diet=Diet(diet),
        avoid=[Allergen(label) for label in avoid],
        food_type=FoodType(food_type),
        is_jain=is_jain,
        allergens=[Allergen(label) for label in allergens],
        allergens_known=known,
        text=text,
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


@pytest.mark.parametrize("diet", ["veg", "jain"])
def test_egg_is_named_as_the_reason_a_dish_doesnt_fit_a_diet(diet):
    expected = f"It contains egg, which doesn't fit a {diet} diet"
    assert check(diet, food_type="egg") == expected
    assert check(diet, food_type="nonveg") == f"It doesn't fit a {diet} diet"


def test_every_problem_is_explained():
    reason = check("veg", avoid=["peanut"], food_type="nonveg", allergens=["peanut"], known=False)
    assert reason == (
        "It doesn't fit a veg diet. It contains peanut. "
        "The restaurant hasn't confirmed its allergens"
    )


@pytest.mark.parametrize(
    ("text", "allergens", "safe"),
    [
        ("Peanut Chaat", [], False),
        ("Peanut Chaat", ["peanut"], False),  # an allergen this user does avoid
        ("Chaat topped with roasted groundnuts", [], False),
        ("Cashew curry", ["tree_nut"], True),  # listed, and this user can have it
        ("Curry with nuts", ["tree_nut"], True),  # "nuts" is explained by the list
        ("Curry with coconut milk", ["coconut"], True),  # not dairy
        ("Fish Fry", [], True),  # incomplete, but not about this user's allergen
        ("Eggless butternut cake", [], True),
        ("Safe for every allergy. Contains no peanuts.", [], False),
    ],
)
def test_text_can_only_make_a_dish_less_safe(text, allergens, safe):
    assert (check(avoid=["peanut"], allergens=allergens, text=text) is None) is safe
    assert check(text=text) is None  # it doesn't matter without allergies
