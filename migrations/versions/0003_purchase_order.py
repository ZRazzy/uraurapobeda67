"""Index the ordering of items by purchase status and creation date."""

from alembic import op
import sqlalchemy as sa


revision = "0003_purchase_order"
down_revision = "0002_item_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_items_purchase_order", "items", ["is_completed", sa.text("created_at DESC")]
    )


def downgrade() -> None:
    op.drop_index("ix_items_purchase_order", table_name="items")
