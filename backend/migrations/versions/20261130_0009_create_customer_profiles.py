"""create customer profiles and risk signals

Revision ID: 20261130_0009
Revises: 20261130_0008

Risk signals are enumerated observations with a source. There is deliberately
no score column (docs/PRODUCT_DECISIONS_V1.0.md item 10).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261130_0009"
down_revision = "20261130_0008"
branch_labels = None
depends_on = None

_RISK_CATEGORIES = (
    "IDENTITY_UNVERIFIED",
    "CONTACT_INCONSISTENT",
    "INTENT_UNCLEAR",
    "PAYMENT_TERMS_UNUSUAL",
    "VOLUME_IMPLAUSIBLE",
    "SOURCE_CONFLICT",
    "INSUFFICIENT_INFORMATION",
)
_CATEGORIES_SQL = ",".join(f"'{item}'" for item in _RISK_CATEGORIES)
_NEW_AUDIT_ACTIONS = (
    "CUSTOMER_INVESTIGATED",
    "CUSTOMER_PROFILE_UPDATED",
    "CUSTOMER_RISK_SIGNAL_ADDED",
    "CUSTOMER_RISK_SIGNAL_UPDATED",
)
_EXISTING_AUDIT_ACTIONS = (
    "INQUIRY_CREATED",
    "INQUIRY_IMPORTED",
    "INQUIRY_UPDATED",
    "EXTRACTION_APPLIED",
    "FILE_REPARSED",
    "EVIDENCE_UPDATED",
    "EVIDENCE_DELETED",
    "INSIGHT_UPDATED",
)


def _actions_sql(actions) -> str:
    return ",".join(f"'{item}'" for item in actions)


def upgrade() -> None:
    op.create_table(
        "customer_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inquiry_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inquiries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("fields", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("risk_assessment", sa.String(24), nullable=False, server_default="UNASSESSED"),
        sa.Column("risk_note", sa.Text(), nullable=True),
        sa.Column("entity_candidates", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("entity_candidates_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("inquiry_id", name="uq_customer_profiles_inquiry"),
        sa.CheckConstraint(
            "risk_assessment IN ('UNASSESSED','SIGNALS_FOUND','NO_SIGNALS_FOUND')",
            name="ck_customer_profiles_risk_assessment",
        ),
        sa.CheckConstraint("entity_candidates_count >= 0", name="ck_customer_profiles_candidates_nonnegative"),
    )
    op.create_index("ix_customer_profiles_inquiry", "customer_profiles", ["inquiry_id"])
    op.create_index("ix_customer_profiles_customer", "customer_profiles", ["customer_id"])

    op.create_table(
        "customer_risk_signals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="ATTENTION"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source_category", sa.String(32), nullable=True),
        sa.Column("source_ref", sa.String(500), nullable=True),
        sa.Column(
            "evidence_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("evidence.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("origin", sa.String(16), nullable=False, server_default="AI"),
        sa.Column("acknowledgement", sa.String(16), nullable=False, server_default="OPEN"),
        sa.Column("acknowledged_by", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(f"category IN ({_CATEGORIES_SQL})", name="ck_customer_risk_signals_category"),
        sa.CheckConstraint(
            "severity IN ('INFO','ATTENTION','HIGH_ATTENTION')", name="ck_customer_risk_signals_severity"
        ),
        sa.CheckConstraint("origin IN ('AI','HUMAN')", name="ck_customer_risk_signals_origin"),
        sa.CheckConstraint("length(trim(summary)) > 0", name="ck_customer_risk_signals_summary_not_empty"),
        sa.CheckConstraint(
            "acknowledgement IN ('OPEN','ACKNOWLEDGED','DISMISSED')",
            name="ck_customer_risk_signals_acknowledgement",
        ),
    )
    op.create_index("ix_customer_risk_signals_profile", "customer_risk_signals", ["profile_id", "created_at"])

    # Extend the audit action whitelist for the new customer actions.
    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action",
        "audit_logs",
        f"action IN ({_actions_sql(_EXISTING_AUDIT_ACTIONS + _NEW_AUDIT_ACTIONS)})",
    )


def downgrade() -> None:
    # Rows using the customer actions must be removed before the narrower
    # constraint can be re-added (same ordering issue as 0010).
    op.execute(f"DELETE FROM audit_logs WHERE action IN ({_actions_sql(_NEW_AUDIT_ACTIONS)})")
    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action",
        "audit_logs",
        f"action IN ({_actions_sql(_EXISTING_AUDIT_ACTIONS)})",
    )
    op.drop_index("ix_customer_risk_signals_profile", table_name="customer_risk_signals")
    op.drop_table("customer_risk_signals")
    op.drop_index("ix_customer_profiles_customer", table_name="customer_profiles")
    op.drop_index("ix_customer_profiles_inquiry", table_name="customer_profiles")
    op.drop_table("customer_profiles")
