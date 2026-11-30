"""create communications and immutable communication versions

Revision ID: 20261130_0007
Revises: 20261130_0006
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261130_0007"
down_revision = "20261130_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "communications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("inquiry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("inquiries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(64), nullable=False, server_default="澄清需求并推进报价"),
        sa.Column("status", sa.String(16), nullable=False, server_default="DRAFT"),
        sa.Column("current_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('DRAFT','SAVED','FINAL_CONFIRMED')", name="ck_communications_status"),
    )
    op.create_index("ix_communications_inquiry", "communications", ["inquiry_id"])

    op.create_table(
        "communication_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("communication_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("communications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("tone", sa.String(32), nullable=False),
        sa.Column("subject", sa.String(300), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("key_points", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("unconfirmed_items", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("origin", sa.String(16), nullable=False, server_default="HUMAN"),
        sa.Column("created_by", sa.String(80), nullable=True),
        sa.Column("based_on_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("communication_id", "version_number", name="uq_communication_version_number"),
        sa.CheckConstraint("version_number >= 1", name="ck_communication_versions_number_positive"),
        sa.CheckConstraint("origin IN ('AI','HUMAN')", name="ck_communication_versions_origin"),
        sa.CheckConstraint("length(trim(body)) > 0", name="ck_communication_versions_body_not_empty"),
    )
    op.create_index("ix_communication_versions_communication", "communication_versions", ["communication_id", "version_number"])


def downgrade() -> None:
    op.drop_index("ix_communication_versions_communication", table_name="communication_versions")
    op.drop_table("communication_versions")
    op.drop_index("ix_communications_inquiry", table_name="communications")
    op.drop_table("communications")
