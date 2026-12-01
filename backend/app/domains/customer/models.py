"""Customer intelligence: background profile fields and risk signals.

Rules from docs/INQUIRY_WORKSPACE_SPEC.md module E and
docs/PRODUCT_DECISIONS_V1.0.md item 10:

- Every background field carries its own information status and source, so an
  inference is never presented as a confirmed fact.
- Risk signals are enumerated observations with evidence, never a score.
  "No result" does not mean "no risk" (spec E.5), so the absence of signals is
  reported as UNASSESSED rather than as a clean verdict.
- Human corrections take precedence over AI output and bump `revision`.
"""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base, optimistic_revision

# Background fields the MVP tracks. Deliberately small: each one must be
# displayable with a source and a status (spec E.2).
PROFILE_FIELDS = (
    "legal_name",
    "country",
    "website",
    "business_description",
    "contact_channel",
    "purchasing_intent",
    "company_size",
    "years_active",
)

# Risk signal categories. These are *observations requiring attention*, not
# fraud determinations (AGENTS.md: risk signals are not fraud determinations).
RISK_CATEGORIES = (
    "IDENTITY_UNVERIFIED",
    "CONTACT_INCONSISTENT",
    "INTENT_UNCLEAR",
    "PAYMENT_TERMS_UNUSUAL",
    "VOLUME_IMPLAUSIBLE",
    "SOURCE_CONFLICT",
    "INSUFFICIENT_INFORMATION",
)

# Severity is an ordinal attention level, not a probability or score.
RISK_SEVERITIES = ("INFO", "ATTENTION", "HIGH_ATTENTION")

# Overall assessment. UNASSESSED is the honest default: no signals found is not
# the same as "no risk" (spec E.5).
ASSESSMENT_STATES = ("UNASSESSED", "SIGNALS_FOUND", "NO_SIGNALS_FOUND")

INFORMATION_STATUSES = ("CONFIRMED", "INFERRED", "NEEDS_CONFIRMATION", "INSUFFICIENT_DATA", "UNAVAILABLE")

_RISK_CATEGORIES_SQL = ",".join(f"'{item}'" for item in RISK_CATEGORIES)
_RISK_SEVERITIES_SQL = ",".join(f"'{item}'" for item in RISK_SEVERITIES)
_ASSESSMENT_SQL = ",".join(f"'{item}'" for item in ASSESSMENT_STATES)


class CustomerProfile(Base):
    """Per-inquiry customer background.

    Scoped to the inquiry rather than only to the customer: the same legal
    entity can be investigated again later with different evidence, and spec
    E.4 requires that switching the resolved entity shows its impact on the
    current inquiry without rewriting history.
    """

    __tablename__ = "customer_profiles"
    __table_args__ = (
        UniqueConstraint("inquiry_id", name="uq_customer_profiles_inquiry"),
        CheckConstraint(f"risk_assessment IN ({_ASSESSMENT_SQL})", name="ck_customer_profiles_risk_assessment"),
        CheckConstraint("entity_candidates_count >= 0", name="ck_customer_profiles_candidates_nonnegative"),
        Index("ix_customer_profiles_customer", "customer_id"),
        Index("ix_customer_profiles_inquiry", "inquiry_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inquiry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="CASCADE")
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    # {field: {value, status, origin, source_category, source_ref, note,
    #          updated_by, updated_at}}
    fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Risk is never a number here; this only records whether an assessment ran.
    risk_assessment: Mapped[str] = mapped_column(String(24), default="UNASSESSED")
    risk_note: Mapped[str | None] = mapped_column(Text)
    # Same-name entities awaiting a human choice (spec E.8).
    entity_candidates: Mapped[list] = mapped_column(JSONB, default=list)
    entity_candidates_count: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__ = optimistic_revision(revision)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CustomerRiskSignal(Base):
    """One observed risk signal with its source.

    There is intentionally no numeric score column. A signal must name what was
    observed and where it came from, so a user can judge it themselves.
    """

    __tablename__ = "customer_risk_signals"
    __table_args__ = (
        CheckConstraint(f"category IN ({_RISK_CATEGORIES_SQL})", name="ck_customer_risk_signals_category"),
        CheckConstraint(f"severity IN ({_RISK_SEVERITIES_SQL})", name="ck_customer_risk_signals_severity"),
        CheckConstraint("origin IN ('AI','HUMAN')", name="ck_customer_risk_signals_origin"),
        CheckConstraint("length(trim(summary)) > 0", name="ck_customer_risk_signals_summary_not_empty"),
        CheckConstraint(
            "acknowledgement IN ('OPEN','ACKNOWLEDGED','DISMISSED')",
            name="ck_customer_risk_signals_acknowledgement",
        ),
        Index("ix_customer_risk_signals_profile", "profile_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customer_profiles.id", ondelete="CASCADE")
    )
    category: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16), default="ATTENTION")
    summary: Mapped[str] = mapped_column(Text)
    # Where the observation came from; keeps "无结果不等于无风险" auditable.
    source_category: Mapped[str | None] = mapped_column(String(32))
    source_ref: Mapped[str | None] = mapped_column(String(500))
    # Optional link to a stored evidence snapshot. RESTRICT would block evidence
    # cleanup, so this is SET NULL: losing the link must not rewrite the signal.
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True
    )
    origin: Mapped[str] = mapped_column(String(16), default="AI")
    acknowledgement: Mapped[str] = mapped_column(String(16), default="OPEN")
    acknowledged_by: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
