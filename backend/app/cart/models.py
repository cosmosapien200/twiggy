from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.catalog.models import Restaurant
from app.core.db import Base


class Cart(Base):
    """A user's dishes from one restaurant. They can have a cart at each, ordered separately.

    An emptied cart stays, so its version keeps going up and old previews can't match it again.
    """

    __tablename__ = "carts"
    __table_args__ = (UniqueConstraint("user_id", "restaurant_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Where all its dishes are from: a dish always goes in its own restaurant's cart.
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"))
    # Goes up on every change, so a preview of an older cart can't be ordered.
    version: Mapped[int] = mapped_column(server_default=text("1"))
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())

    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart", cascade="all, delete-orphan", order_by="CartItem.dish_id"
    )
    restaurant: Mapped[Restaurant] = relationship()


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity_positive"),)

    cart_id: Mapped[UUID] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True
    )
    quantity: Mapped[int]
    # The safety warning the user accepted for this dish. If the warning changes, they must accept
    # the new one.
    accepted_warning: Mapped[str | None]

    cart: Mapped[Cart] = relationship(back_populates="items")
