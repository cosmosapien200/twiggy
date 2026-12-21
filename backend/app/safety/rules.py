from collections.abc import Collection

from app.safety.types import Allergen, Diet, FoodType


def why_unsafe(
    *,
    diet: Diet,
    avoid: Collection[Allergen],
    food_type: FoodType,
    is_jain: bool,
    allergens: Collection[Allergen],
    allergens_known: bool,
) -> str | None:
    """Explain why a user must not get a dish, or return None if it is fine.

    This is the only place that decides. Search, menus, carts and orders all call it.
    """
    suits_diet = {
        Diet.VEG: food_type == FoodType.VEG,
        Diet.JAIN: is_jain,
        Diet.EGGETARIAN: food_type in (FoodType.VEG, FoodType.EGG),
        Diet.NONVEG: True,
    }[diet]
    if not suits_diet:
        return f"It doesn't fit a {diet.value} diet"

    contains = set(allergens)
    if food_type == FoodType.EGG:
        contains.add(Allergen.EGG)  # even if the restaurant forgot to list it
    if found := sorted(contains & set(avoid)):
        return "It contains " + ", ".join(label.replace("_", " ") for label in found)
    if avoid and not allergens_known:
        return "The restaurant hasn't confirmed its allergens"
    return None
