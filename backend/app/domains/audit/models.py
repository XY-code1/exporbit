"""Append-only audit trail for business mutations.

Specified in `docs/DATA_MODEL_DESIGN.md:52`. Distinct from `llm_runs`, which
audits *provider calls*; this table audits *business changes* and answers
"who changed what, when, from which value to which value".

Rules:
- Append-only. There is no update or delete path.
- Written inside the caller's transaction, so a rolled-back business change
  cannot leave an orphan audit row, and a committed change cannot lose one.
- `before_json` / `after_json` hold the changed subset, not whole entities.
- Never store credentials. Raw inquiry text is not copied here; field-level
  diffs may contain business values the user already owns.
"""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base

# Business actions that must be attributable.
ACTIONS = (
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
    "PRODUCT_CREATED",
    "PRODUCT_UPDATED",
    "PRODUCT_DELETED",
)

ACTOR_TYPES = ("HUMAN", "AI", "SYSTEM")

_ACTIONS_SQL = ",".join(f"'{action}'" for action in ACTIONS)
_ACTOR_TYPES_SQL = ",".join(f"'{actor}'" for actor in ACTOR_TYPES)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(f"actor_type IN ({_ACTOR_TYPES_SQL})", name="ck_audit_logs_actor_type"),
        CheckConstraint(f"action IN ({_ACTIONS_SQL})", name="ck_audit_logs_action"),
        Index("ix_audit_logs_entity_created", "entity_type", "entity_id", "created_at"),
        Index("ix_audit_logs_inquiry_created", "inquiry_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[str] = mapped_column(String(80))
    actor_type: Mapped[str] = mapped_column(String(16))
    # Keep the audit row even if the inquiry is removed: the trail outlives the
    # record it describes, so this FK is nullable with SET NULL.
    inquiry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="SET NULL"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    action: Mapped[str] = mapped_column(String(32))
    before_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    after_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
