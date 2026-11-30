"""create append-only audit logs

Revision ID: 20261130_0008
Revises: 20261130_0007
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261130_0008"
down_revision = "20261130_0007"
branch_labels = None
depends_on = None

_ACTIONS = (
    "INQUIRY_CREATED",
    "INQUIRY_IMPORTED",
    "INQUIRY_UPDATED",
    "EXTRACTION_APPLIED",
    "FILE_REPARSED",
    "EVIDENCE_UPDATED",
    "EVIDENCE_DELETED",
    "INSIGHT_UPDATED",
)
_ACTIONS_SQL = ",".join(f"'{action}'" for action in _ACTIONS)


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("actor_id", sa.String(80), nullable=False),
        sa.Column("actor_type", sa.String(16), nullable=False),
        # SET NULL, not CASCADE: the trail must outlive the record it describes.
        sa.Column(
            "inquiry_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inquiries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("before_json", postgresql.JSONB(), nullable=True),
        sa.Column("after_json", postgresql.JSONB(), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("actor_type IN ('HUMAN','AI','SYSTEM')", name="ck_audit_logs_actor_type"),
        sa.CheckConstraint(f"action IN ({_ACTIONS_SQL})", name="ck_audit_logs_action"),
    )
    op.create_index("ix_audit_logs_entity_created", "audit_logs", ["entity_type", "entity_id", "created_at"])
    op.create_index("ix_audit_logs_inquiry_created", "audit_logs", ["inquiry_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_inquiry_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity_created", table_name="audit_logs")
    op.drop_table("audit_logs")
