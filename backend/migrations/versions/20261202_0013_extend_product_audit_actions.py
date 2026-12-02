"""extend the audit action whitelist with product actions

Revision ID: 20261202_0013
Revises: 20261201_0012
"""
from alembic import op

revision = "20261202_0013"
down_revision = "20261201_0012"
branch_labels = None
depends_on = None

_PREVIOUS = (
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
    "ACTION_CREATED",
    "ACTION_UPDATED",
)
_NEW = (
    "PRODUCT_CREATED",
    "PRODUCT_UPDATED",
    "PRODUCT_DELETED",
)


def _sql(actions) -> str:
    return ",".join(f"'{item}'" for item in actions)


def upgrade() -> None:
    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action", "audit_logs", f"action IN ({_sql(_PREVIOUS + _NEW)})"
    )


def downgrade() -> None:
    op.drop_constraint("ck_audit_logs_action", "audit_logs", type_="check")
    op.create_check_constraint(
        "ck_audit_logs_action", "audit_logs", f"action IN ({_sql(_PREVIOUS)})"
    )
    op.execute(f"DELETE FROM audit_logs WHERE action IN ({_sql(_NEW)})")
