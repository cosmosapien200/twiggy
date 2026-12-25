from collections.abc import Collection

from app.safety.allergens import unlisted_mentions
from app.safety.types import Allergen, Diet, FoodType

# Each diet allows only some of what the one before it does.
_LOOSE_TO_STRICT = [Diet.NONVEG, Diet.EGGETARIAN, Diet.VEG, Diet.JAIN]


def stricter_diet(one: Diet, other: Diet) -> Diet:
    return max(one, other, key=_LOOSE_TO_STRICT.index)


def why_unsafe(
    *,
    diet: Diet,
    avoid: Collection[Allergen],
    food_type: FoodType,
    is_jain: bool,
    allergens: Collection[Allergen],
    allergens_known: bool,
    text: str,
) -> str | None:
    """Explain every way a dish is unsafe for a user, or return None if it is fine.

    This is the only place that decides. Search, menus, carts and orders all call it. The text is
    the dish's name and description. It can only make a dish less safe, never safer.
    """
    reasons = []
    suits_diet = {
        Diet.VEG: food_type == FoodType.VEG,
        Diet.JAIN: is_jain,
        Diet.EGGETARIAN: food_type in (FoodType.VEG, FoodType.EGG),
        Diet.NONVEG: True,
    }[diet]
    if not suits_diet:
        # Many people don't expect egg in a brownie, for example.
        problem = "It contains egg, which" if food_type == FoodType.EGG else "It"
        reasons.append(f"{problem} doesn't fit a {diet.value} diet")

    contains = set(allergens)
    if food_type == FoodType.EGG:
        contains.add(Allergen.EGG)  # even if the restaurant forgot to list it
    if found := sorted(contains & set(avoid)):
        reasons.append("It contains " + ", ".join(label.replace("_", " ") for label in found))
    if avoid and not allergens_known:
        reasons.append("The restaurant hasn't confirmed its allergens")
    if words := unlisted_mentions(text, contains, avoid):
        reasons.append(f"Its allergen list leaves out {', '.join(words)}, which its text mentions")
    return ". ".join(reasons) or None
