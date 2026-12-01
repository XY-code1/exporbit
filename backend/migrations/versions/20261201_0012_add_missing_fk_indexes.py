"""add missing foreign-key indexes

Both columns are RESTRICT foreign keys with no index whose leading column is
the FK, so deleting a product or insight scans the child table, and
"which inquiries matched this product" / "which actions cite this insight"
lookups are sequential scans. The ORM models already declared these indexes
(`index=True`); the migrations never created them, which also kept
`alembic check` failing.

Revision ID: 20261201_0012
Revises: 20261201_0011
"""
from alembic import op

revision = "20261201_0012"
down_revision = "20261201_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_inquiry_product_matches_product_id", "inquiry_product_matches", ["product_id"])
    op.create_index("ix_business_actions_insight_id", "business_actions", ["insight_id"])


def downgrade() -> None:
    op.drop_index("ix_business_actions_insight_id", table_name="business_actions")
    op.drop_index("ix_inquiry_product_matches_product_id", table_name="inquiry_product_matches")
