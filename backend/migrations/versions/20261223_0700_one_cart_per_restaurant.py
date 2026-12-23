"""one cart per restaurant

Revision ID: 3f0c8d21b7aa
Revises: 17a6742e4687
Create Date: 2026-12-23 07:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3f0c8d21b7aa"
down_revision: str | Sequence[str] | None = "17a6742e4687"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Existing carts keep their dishes, and existing previews keep working."""
    op.add_column("carts", sa.Column("restaurant_id", sa.Text(), nullable=True))
    op.add_column(
        "carts",
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column("order_previews", sa.Column("cart_id", sa.Uuid(), nullable=True))
    op.drop_constraint("uq_carts_user_id", "carts", type_="unique")

    # Until now, all of a cart's dishes came from one restaurant.
    op.execute("""
        UPDATE carts SET restaurant_id = (
            SELECT dishes.restaurant_id FROM cart_items
            JOIN dishes ON dishes.id = cart_items.dish_id
            WHERE cart_items.cart_id = carts.id LIMIT 1
        )
    """)
    op.execute("DELETE FROM carts WHERE restaurant_id IS NULL")
    op.create_unique_constraint(
        op.f("uq_carts_user_id_restaurant_id"), "carts", ["user_id", "restaurant_id"]
    )

    # Every preview needs a cart. Where that cart is gone, add an empty one whose version is
    # already past the previews', so they can't match it after it is filled again.
    op.execute("""
        CREATE TEMPORARY TABLE preview_restaurants ON COMMIT DROP AS
        SELECT DISTINCT order_previews.id, order_previews.user_id, order_previews.cart_version,
            dishes.restaurant_id
        FROM order_previews
        JOIN order_preview_items ON order_preview_items.preview_id = order_previews.id
        JOIN dishes ON dishes.id = order_preview_items.dish_id
    """)
    op.execute("""
        INSERT INTO carts (id, user_id, restaurant_id, version)
        SELECT gen_random_uuid(), user_id, restaurant_id, max(cart_version) + 1
        FROM preview_restaurants GROUP BY user_id, restaurant_id
        ON CONFLICT (user_id, restaurant_id) DO NOTHING
    """)
    op.execute("""
        UPDATE order_previews SET cart_id = carts.id
        FROM preview_restaurants JOIN carts USING (user_id, restaurant_id)
        WHERE preview_restaurants.id = order_previews.id
    """)

    op.alter_column("carts", "restaurant_id", nullable=False)
    op.alter_column("order_previews", "cart_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_carts_restaurant_id"),
        "carts",
        "restaurants",
        ["restaurant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f("fk_order_previews_cart_id"), "order_previews", "carts", ["cart_id"], ["id"]
    )


def downgrade() -> None:
    """Keeps only the cart each user changed last. Their others are lost."""
    op.drop_constraint(op.f("fk_order_previews_cart_id"), "order_previews", type_="foreignkey")
    op.drop_column("order_previews", "cart_id")
    op.execute("""
        DELETE FROM carts WHERE id NOT IN (
            SELECT DISTINCT ON (user_id) id FROM carts
            ORDER BY user_id,
                EXISTS (SELECT 1 FROM cart_items WHERE cart_id = carts.id) DESC, changed_at DESC
        )
    """)
    op.drop_constraint(op.f("fk_carts_restaurant_id"), "carts", type_="foreignkey")
    op.drop_constraint(op.f("uq_carts_user_id_restaurant_id"), "carts", type_="unique")
    op.create_unique_constraint("uq_carts_user_id", "carts", ["user_id"])
    op.drop_column("carts", "changed_at")
    op.drop_column("carts", "restaurant_id")
