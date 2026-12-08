"""Add an optional note to wishlist items."""

from alembic import op
import sqlalchemy as sa


revision = "0002_item_notes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("items", sa.Column("notes", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("items", "notes")
