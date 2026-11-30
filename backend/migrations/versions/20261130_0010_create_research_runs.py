"""create business questions, research runs and discovery candidates

Revision ID: 20261130_0010
Revises: 20261130_0009

Discovery candidates are the gate between a provider result and the evidence
chain (docs/PROVIDER_DESIGN.md section 5), so they carry the same DEMO
enforcement as `evidence`.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261130_0010"
down_revision = "20261130_0009"
branch_labels = None
depends_on = None

_PREVIOUS_AUDIT_ACTIONS = (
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
)
_NEW_AUDIT_ACTIONS = (
    "BUSINESS_QUESTION_ADDED",
    "BUSINESS_QUESTION_UPDATED",
    "RESEARCH_RUN_EXECUTED",
    "DISCOVERY_CANDIDATE_DECIDED",
)


def _sql(actions) -> str:
    return ",".join(f"'{item}'" for item in actions)


def upgrade() -> None:
    op.create_table(
        "business_questions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inquiry_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inquiries.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="OPEN"),
        sa.Column("origin", sa.String(16), nullable=False, server_default="HUMAN"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('OPEN','RESEARCHING','ANSWERED','DISMISSED')", name="ck_business_questions_status"
        ),
        sa.CheckConstraint("origin IN ('AI','HUMAN')", name="ck_business_questions_origin"),
        sa.CheckConstraint("length(trim(text)) > 0", name="ck_business_questions_text_not_empty"),
    )
    op.create_index("ix_business_questions_inquiry", "business_questions", ["inquiry_id"])
    op.create_index("ix_business_questions_inquiry_status", "business_questions", ["inquiry_id", "status"])
    op.create_index("ix_business_questions_inquiry_sort", "business_questions", ["inquiry_id", "sort_order"])

    op.create_table(
        "research_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inquiry_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inquiries.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "question_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("business_questions.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="RUNNING"),
        sa.Column("provider_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("succeeded_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider_results", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('RUNNING','SUCCESS','PARTIAL_SUCCESS','FAILED')", name="ck_research_runs_status"
        ),
        sa.CheckConstraint("provider_count >= 0", name="ck_research_runs_provider_count"),
        sa.CheckConstraint("succeeded_count >= 0", name="ck_research_runs_succeeded_count"),
        sa.CheckConstraint("failed_count >= 0", name="ck_research_runs_failed_count"),
    )
    op.create_index("ix_research_runs_inquiry", "research_runs", ["inquiry_id"])
    op.create_index("ix_research_runs_inquiry_created", "research_runs", ["inquiry_id", "created_at"])

    op.create_table(
        "discovery_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inquiry_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inquiries.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "run_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("research_runs.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column(
            "provider_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("source_providers.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column("provider_code", sa.String(64), nullable=False),
        sa.Column("provider_mode", sa.String(16), nullable=False),
        sa.Column("source_category", sa.String(32), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("canonical_url", sa.String(500), nullable=True),
        sa.Column("captured_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("source_published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usage_note", sa.String(500), nullable=True),
        sa.Column("state", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("decided_by", sa.String(80), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "evidence_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("state IN ('PENDING','ACCEPTED','REJECTED')", name="ck_discovery_candidates_state"),
        sa.CheckConstraint(
            "provider_mode IN ('LIVE','MANUAL','DEMO','PLANNED')", name="ck_discovery_candidates_mode"
        ),
        sa.CheckConstraint("is_demo = (provider_mode = 'DEMO')", name="ck_discovery_candidates_demo_flag"),
        sa.CheckConstraint("length(trim(captured_text)) > 0", name="ck_discovery_candidates_snapshot_not_empty"),
        sa.UniqueConstraint("evidence_id", name="uq_discovery_candidates_evidence"),
    )
    op.create_index("ix_discovery_candidates_inquiry", "discovery_candidates", ["inquiry_id"])
    op.create_index("ix_discovery_candidates_run", "discovery_candidates", ["run_id", "created_at"])
    op.create_index("ix_discovery_candidates_inquiry_state", "discovery_candidates", ["inquiry_id", "state"])

    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action",
        "audit_logs",
        f"action IN ({_sql(_PREVIOUS_AUDIT_ACTIONS + _NEW_AUDIT_ACTIONS)})",
    )


def downgrade() -> None:
    # Audit rows using the new actions must go before the narrower constraint
    # can be re-added, otherwise the ADD CONSTRAINT fails with a CheckViolation.
    # Dropping them is the only consistent option: the enum values they use will
    # no longer exist.
    op.execute(
        "DELETE FROM audit_logs WHERE action IN "
        f"({_sql(_NEW_AUDIT_ACTIONS)})"
    )
    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action", "audit_logs", f"action IN ({_sql(_PREVIOUS_AUDIT_ACTIONS)})"
    )
    op.drop_index("ix_discovery_candidates_inquiry_state", table_name="discovery_candidates")
    op.drop_index("ix_discovery_candidates_run", table_name="discovery_candidates")
    op.drop_index("ix_discovery_candidates_inquiry", table_name="discovery_candidates")
    op.drop_table("discovery_candidates")
    op.drop_index("ix_research_runs_inquiry_created", table_name="research_runs")
    op.drop_index("ix_research_runs_inquiry", table_name="research_runs")
    op.drop_table("research_runs")
    op.drop_index("ix_business_questions_inquiry_sort", table_name="business_questions")
    op.drop_index("ix_business_questions_inquiry_status", table_name="business_questions")
    op.drop_index("ix_business_questions_inquiry", table_name="business_questions")
    op.drop_table("business_questions")
