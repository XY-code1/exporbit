"""create product catalog and inquiry product matches

Revision ID: 20261130_0006
Revises: 20261118_0005
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261130_0006"
down_revision = "20261118_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sku", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(80), nullable=True),
        sa.Column("specifications", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("moq", sa.Integer(), nullable=True),
        sa.Column("capabilities", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('ACTIVE','INACTIVE')", name="ck_products_status"),
        sa.CheckConstraint("moq IS NULL OR moq >= 0", name="ck_products_moq_nonnegative"),
    )
    op.create_index("ix_products_status", "products", ["status"])

    op.create_table(
        "inquiry_product_matches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("inquiry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("inquiries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("overall_status", sa.String(16), nullable=False, server_default="UNKNOWN"),
        sa.Column("dimension_results", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("confirmation", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("origin", sa.String(16), nullable=False, server_default="AI"),
        sa.Column("confirmed_by", sa.String(80), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("inquiry_id", "product_id", name="uq_inquiry_product_match"),
        sa.CheckConstraint(
            "overall_status IN ('MATCH','MISMATCH','UNKNOWN')", name="ck_inquiry_product_matches_overall",
        ),
        sa.CheckConstraint(
            "confirmation IN ('PENDING','CONFIRMED','REJECTED')", name="ck_inquiry_product_matches_confirmation",
        ),
        sa.CheckConstraint("origin IN ('AI','HUMAN')", name="ck_inquiry_product_matches_origin"),
    )
    op.create_index("ix_inquiry_product_matches_inquiry", "inquiry_product_matches", ["inquiry_id"])


def downgrade() -> None:
    op.drop_index("ix_inquiry_product_matches_inquiry", table_name="inquiry_product_matches")
    op.drop_table("inquiry_product_matches")
    op.drop_index("ix_products_status", table_name="products")
    op.drop_table("products")
