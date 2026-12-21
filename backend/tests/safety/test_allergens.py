import pytest

from app.safety.allergens import parse_allergens
from app.safety.types import Allergen


@pytest.mark.parametrize("allergen", list(Allergen))
def test_our_own_labels_are_understood(allergen):
    assert parse_allergens([allergen.value]) == {allergen}


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Peanuts", {Allergen.PEANUT}),
        (" groundnut ", {Allergen.PEANUT}),
        ("Tree Nuts", {Allergen.TREE_NUT}),
        ("tree-nut", {Allergen.TREE_NUT}),
        ("milk", {Allergen.DAIRY}),
        ("eggs", {Allergen.EGG}),
        ("nuts", {Allergen.PEANUT, Allergen.TREE_NUT}),
        ("seafood", {Allergen.FISH, Allergen.SHELLFISH}),
    ],
)
def test_other_names_are_understood(label, expected):
    assert parse_allergens([label]) == expected


@pytest.mark.parametrize("label", ["kryptonite", "", "s"])
def test_unknown_labels_are_never_ignored(label):
    with pytest.raises(ValueError, match="Unknown allergen"):
        parse_allergens(["peanut", label])
