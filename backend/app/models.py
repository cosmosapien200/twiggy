"""Imports every feature's models so Base.metadata, and Alembic, sees all tables."""

from app.auth.models import AuthToken, User
from app.cart.models import Cart, CartItem
from app.catalog.models import Dish, DishAllergen, Restaurant
from app.core.db import Base
from app.genie.models import Chat, ChatAllergen, ChatBill, ChatMessage
from app.locations.models import City
from app.orders.models import Order, OrderPreview, OrderPreviewItem
from app.pricing.models import DeliveryFeeTier, Offer, OfferDish, OfferRestaurant
from app.profile.models import Profile, ProfileAllergen

__all__ = [
    "AuthToken",
    "Base",
    "Cart",
    "CartItem",
    "Chat",
    "ChatAllergen",
    "ChatBill",
    "ChatMessage",
    "City",
    "DeliveryFeeTier",
    "Dish",
    "DishAllergen",
    "Offer",
    "OfferDish",
    "OfferRestaurant",
    "Order",
    "OrderPreview",
    "OrderPreviewItem",
    "Profile",
    "ProfileAllergen",
    "Restaurant",
    "User",
]
