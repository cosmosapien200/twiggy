import re
from collections.abc import Collection, Iterable

from app.safety.types import Allergen

# Other names people and datasets use. Vague words cover everything they could mean.
_ALIASES: dict[str, set[Allergen]] = {
    "almond": {Allergen.TREE_NUT},
    "cashew": {Allergen.TREE_NUT},
    "cheese": {Allergen.DAIRY},
    "crab": {Allergen.SHELLFISH},
    "crustacean": {Allergen.SHELLFISH},
    "groundnut": {Allergen.PEANUT},
    "hazelnut": {Allergen.TREE_NUT},
    "lactose": {Allergen.DAIRY},
    "milk": {Allergen.DAIRY},
    "mollusc": {Allergen.SHELLFISH},
    "nut": {Allergen.PEANUT, Allergen.TREE_NUT},
    "pistachio": {Allergen.TREE_NUT},
    "prawn": {Allergen.SHELLFISH},
    "seafood": {Allergen.FISH, Allergen.SHELLFISH},
    "shrimp": {Allergen.SHELLFISH},
    "soya": {Allergen.SOY},
    "soybean": {Allergen.SOY},
    "sulfite": {Allergen.SULPHITE},
    "til": {Allergen.SESAME},
    "walnut": {Allergen.TREE_NUT},
    "wheat": {Allergen.GLUTEN},
}
_KNOWN = {allergen.value: {allergen} for allergen in Allergen} | _ALIASES
_PLANT_MILK = re.compile(r"\b(almond|cashew|coconut|oat|soya?)[ -]milk\b")


def parse_allergens(labels: Iterable[str]) -> set[Allergen]:
    """Convert labels such as "Peanuts" or "milk" to allergens.

    Raises ValueError for a label we don't know, because ignoring it could be dangerous.
    """
    found: set[Allergen] = set()
    for label in labels:
        name = "_".join(label.lower().replace("-", " ").replace("_", " ").split())
        match = _find(name)
        if match is None:
            supported = ", ".join(sorted(Allergen))
            raise ValueError(f"Unknown allergen {label!r}. Supported: {supported}")
        found |= match
    return found


def unlisted_mentions(
    text: str, listed: Collection[Allergen], avoid: Collection[Allergen]
) -> list[str]:
    """Return the words in a dish's text that name an allergen to avoid that its list leaves out.

    Other missing allergens don't count: the contest's dataset has no fish label, so "Fish Fry"
    lists nothing, and that is no reason to refuse it to someone allergic to peanuts.

    A vague word such as "nuts" is fine if the list has anything it could mean. "Peanut-free" still
    counts as a mention: a false alarm is safer than trusting text anyone could have written.
    """
    text = _PLANT_MILK.sub(r"\1", text.lower())  # coconut milk isn't dairy
    words = set(re.findall(r"[a-z]+", text))
    return sorted(
        word
        for word in words
        if (match := _find(word)) and match & set(avoid) and not match & set(listed)
    )


def _find(name: str) -> set[Allergen] | None:
    return _KNOWN.get(name) or _KNOWN.get(name.removesuffix("s"))
