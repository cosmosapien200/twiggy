from enum import StrEnum


class Diet(StrEnum):
    """What a user eats. Values match the eval token contract."""

    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class FoodType(StrEnum):
    """What a dish contains."""

    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


class Allergen(StrEnum):
    """The only allergen labels we store. Everything else is converted to these or rejected."""

    CELERY = "celery"
    COCONUT = "coconut"
    DAIRY = "dairy"
    EGG = "egg"
    FISH = "fish"
    GLUTEN = "gluten"
    LUPIN = "lupin"
    MUSTARD = "mustard"
    PEANUT = "peanut"
    SESAME = "sesame"
    SHELLFISH = "shellfish"
    SOY = "soy"
    SULPHITE = "sulphite"
    TREE_NUT = "tree_nut"
