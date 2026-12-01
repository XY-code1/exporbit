"""create business actions and extend the audit action whitelist

Revision ID: 20261201_0011
Revises: 20261130_0010
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261201_0011"
down_revision = "20261130_0010"
branch_labels = None
depends_on = None

_EXISTING_AUDIT_ACTIONS = (
    "INQUIRY_CREATED",
    "INQUIRY_IMPORTED",
    "INQUIRY_UPDATED",
    "EXTRACTION_APPLIED",
    "FILE_REPARSED",
    "EVIDENCE_UPDATED",
    "EVIDENCE_DELETED",
    "INSIGHT_UPDATED",
    "CUSTOMER_INVESTIGATED",
    "CUSTOMER_PROFILE_UPDATED",
    "CUSTOMER_RISK_SIGNAL_ADDED",
    "CUSTOMER_RISK_SIGNAL_UPDATED",
    "BUSINESS_QUESTION_ADDED",
    "BUSINESS_QUESTION_UPDATED",
    "RESEARCH_RUN_EXECUTED",
    "DISCOVERY_CANDIDATE_DECIDED",
)
_NEW_AUDIT_ACTIONS = (
    "ACTION_CREATED",
    "ACTION_UPDATED",
)


def _actions_sql(actions) -> str:
    return ",".join(f"'{item}'" for item in actions)


def upgrade() -> None:
    op.create_table(
        "business_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inquiry_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inquiries.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "insight_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("insights.id", ondelete="RESTRICT"), nullable=False,
        ),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="MEDIUM"),
        sa.Column("action_object", sa.String(16), nullable=True),
        sa.Column("owner_id", sa.String(80), nullable=True),
        sa.Column("origin", sa.String(16), nullable=False, server_default="AI"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('PENDING','CONFIRMED','DISMISSED','NEEDS_REVIEW')",
            name="ck_business_actions_status",
        ),
        sa.CheckConstraint("priority IN ('LOW','MEDIUM','HIGH')", name="ck_business_actions_priority"),
        sa.CheckConstraint("origin IN ('AI','HUMAN')", name="ck_business_actions_origin"),
        sa.CheckConstraint(
            "action_object IS NULL OR action_object IN ('CUSTOMER_INQUIRY','INTERNAL_VERIFY','DEFER')",
            name="ck_business_actions_object",
        ),
    )
    op.create_index("ix_business_actions_inquiry_status", "business_actions", ["inquiry_id", "status"])
    op.create_index("ix_business_actions_inquiry_created", "business_actions", ["inquiry_id", "created_at"])

    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action",
        "audit_logs",
        f"action IN ({_actions_sql(_EXISTING_AUDIT_ACTIONS + _NEW_AUDIT_ACTIONS)})",
    )


def downgrade() -> None:
    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action", "audit_logs", f"action IN ({_actions_sql(_EXISTING_AUDIT_ACTIONS)})"
    )
    op.execute(f"DELETE FROM audit_logs WHERE action IN ({_actions_sql(_NEW_AUDIT_ACTIONS)})")
    op.drop_index("ix_business_actions_inquiry_created", table_name="business_actions")
    op.drop_index("ix_business_actions_inquiry_status", table_name="business_actions")
    op.drop_table("business_actions")
