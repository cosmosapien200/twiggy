from collections.abc import Iterable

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


def parse_allergens(labels: Iterable[str]) -> set[Allergen]:
    """Convert labels such as "Peanuts" or "milk" to allergens.

    Raises ValueError for a label we don't know, because ignoring it could be dangerous.
    """
    found: set[Allergen] = set()
    for label in labels:
        name = "_".join(label.lower().replace("-", " ").replace("_", " ").split())
        match = _KNOWN.get(name) or _KNOWN.get(name.removesuffix("s"))
        if match is None:
            supported = ", ".join(sorted(Allergen))
            raise ValueError(f"Unknown allergen {label!r}. Supported: {supported}")
        found |= match
    return found
