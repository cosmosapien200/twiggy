from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class OrderPreview(Base):
    """Exactly what the user was shown before confirming. The id is the confirmation id.

    Totals aren't stored: total = items + delivery fee - discount.
    """

    __tablename__ = "order_previews"
    __table_args__ = (
        CheckConstraint("delivery_fee_paise >= 0", name="fee_not_negative"),
        CheckConstraint("discount_paise >= 0", name="discount_not_negative"),
        UniqueConstraint("id", "user_id"),  # target of the orders foreign key
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cart_id: Mapped[UUID] = mapped_column(ForeignKey("carts.id"))
    cart_version: Mapped[int]
    # Copied from the profile, so later address changes don't affect past orders.
    # Users without an address get just their city.
    delivery_address: Mapped[str]
    delivery_fee_paise: Mapped[int]
    offer_id: Mapped[int | None] = mapped_column(ForeignKey("offers.id"))
    discount_paise: Mapped[int]  # free delivery is a discount equal to the fee
    eta_minutes: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]
    # The user's budget as they knew it, which this bill was compared with. NULL means none.
    known_budget_paise: Mapped[int | None]
    # When an agent was told to ask the user again, because the order is large.
    asked_again_at: Mapped[datetime | None]

    items: Mapped[list["OrderPreviewItem"]] = relationship(
        cascade="all, delete-orphan", order_by="OrderPreviewItem.dish_id"
    )


class OrderPreviewItem(Base):
    """Name and price are copied, so menu changes don't affect what was confirmed."""

    __tablename__ = "order_preview_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price_paise > 0", name="price_positive"),
    )

    preview_id: Mapped[UUID] = mapped_column(
        ForeignKey("order_previews.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    dish_name: Mapped[str]
    unit_price_paise: Mapped[int]
    quantity: Mapped[int]
    warning: Mapped[str | None]  # the safety warning the user accepted, if the dish was unsafe


class Order(Base):
    """A confirmed preview. Its items, bill and address are the preview's.

    Its status is worked out from the stage times, so no background job is needed.
    """

    __tablename__ = "orders"
    __table_args__ = (
        # user_id repeats the preview's, but this key stops the two from ever disagreeing.
        # It also means nobody can order with another user's confirmation id.
        ForeignKeyConstraint(
            ["preview_id", "user_id"], ["order_previews.id", "order_previews.user_id"]
        ),
        UniqueConstraint("preview_id"),  # a confirmation id works once
        CheckConstraint(
            "placed_at <= accepted_at AND accepted_at <= preparing_at"
            " AND preparing_at <= out_for_delivery_at AND out_for_delivery_at <= delivered_at",
            name="stages_in_order",
        ),
        Index(None, "user_id", "placed_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    preview_id: Mapped[UUID]
    # Planned when the order is placed. A stage is reached once its time has passed.
    placed_at: Mapped[datetime]
    accepted_at: Mapped[datetime]
    preparing_at: Mapped[datetime]
    out_for_delivery_at: Mapped[datetime]
    delivered_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]

    preview: Mapped[OrderPreview] = relationship()
