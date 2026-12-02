"""Research runs, business questions and discovery candidates.

Rules from docs/PROVIDER_DESIGN.md and docs/INQUIRY_WORKSPACE_SPEC.md:

- A research run spans several providers. One provider failing must not fail
  the run: the run is recorded as PARTIAL_SUCCESS and successful results are
  kept (PROVIDER_DESIGN.md section 6).
- Provider output is a *discovery candidate* first. Only an explicit human
  acceptance promotes it to Evidence (PROVIDER_DESIGN.md section 5). Writing
  provider output straight into `evidence` would skip that gate.
- DEMO content keeps `is_demo = true` end to end and must never be described
  as a live search result.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base, optimistic_revision

QUESTION_STATUSES = ("OPEN", "RESEARCHING", "ANSWERED", "DISMISSED")
QUESTION_ORIGINS = ("AI", "HUMAN")

# A run that reached no provider at all is FAILED; a run where some providers
# worked is PARTIAL_SUCCESS. Both are distinct from SUCCESS so an incomplete
# result is never presented as complete.
RUN_STATUSES = ("RUNNING", "SUCCESS", "PARTIAL_SUCCESS", "FAILED")

CANDIDATE_STATES = ("PENDING", "ACCEPTED", "REJECTED")

_QUESTION_STATUSES_SQL = ",".join(f"'{item}'" for item in QUESTION_STATUSES)
_RUN_STATUSES_SQL = ",".join(f"'{item}'" for item in RUN_STATUSES)
_CANDIDATE_STATES_SQL = ",".join(f"'{item}'" for item in CANDIDATE_STATES)


class BusinessQuestion(Base):
    """A research question attached to an inquiry.

    Specified in docs/DATA_MODEL_DESIGN.md:43 but never created until now; the
    prototype kept questions in localStorage, so they were lost on reload.
    """

    __tablename__ = "business_questions"
    __table_args__ = (
        CheckConstraint(f"status IN ({_QUESTION_STATUSES_SQL})", name="ck_business_questions_status"),
        CheckConstraint("origin IN ('AI','HUMAN')", name="ck_business_questions_origin"),
        CheckConstraint("length(trim(text)) > 0", name="ck_business_questions_text_not_empty"),
        Index("ix_business_questions_inquiry", "inquiry_id"),
        Index("ix_business_questions_inquiry_status", "inquiry_id", "status"),
        Index("ix_business_questions_inquiry_sort", "inquiry_id", "sort_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inquiry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="CASCADE")
    )
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="OPEN")
    origin: Mapped[str] = mapped_column(String(16), default="HUMAN")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__ = optimistic_revision(revision)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ResearchRun(Base):
    """One research execution across one or more providers."""

    __tablename__ = "research_runs"
    __table_args__ = (
        CheckConstraint(f"status IN ({_RUN_STATUSES_SQL})", name="ck_research_runs_status"),
        CheckConstraint("provider_count >= 0", name="ck_research_runs_provider_count"),
        CheckConstraint("succeeded_count >= 0", name="ck_research_runs_succeeded_count"),
        CheckConstraint("failed_count >= 0", name="ck_research_runs_failed_count"),
        Index("ix_research_runs_inquiry", "inquiry_id"),
        Index("ix_research_runs_inquiry_created", "inquiry_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inquiry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="CASCADE")
    )
    # Keep the run even if its question is deleted: the history explains what
    # was asked at the time.
    question_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("business_questions.id", ondelete="SET NULL"), nullable=True
    )
    query: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="RUNNING")
    provider_count: Mapped[int] = mapped_column(Integer, default=0)
    succeeded_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    # Per-provider outcome: [{provider_code, provider_mode, status, error_code,
    #                         candidate_count, is_demo}]
    provider_results: Mapped[list] = mapped_column(JSONB, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DiscoveryCandidate(Base):
    """Provider output awaiting a human decision.

    This is the gate between a provider result and the evidence chain. A
    candidate carries the same snapshot and hash as evidence would, so the
    promotion does not have to re-fetch anything and cannot silently change the
    captured text.
    """

    __tablename__ = "discovery_candidates"
    __table_args__ = (
        CheckConstraint(f"state IN ({_CANDIDATE_STATES_SQL})", name="ck_discovery_candidates_state"),
        CheckConstraint("provider_mode IN ('LIVE','MANUAL','DEMO','PLANNED')", name="ck_discovery_candidates_mode"),
        # Same machine-enforced DEMO rule as `evidence`: the flag cannot drift
        # from the provider mode.
        CheckConstraint("is_demo = (provider_mode = 'DEMO')", name="ck_discovery_candidates_demo_flag"),
        CheckConstraint("length(trim(captured_text)) > 0", name="ck_discovery_candidates_snapshot_not_empty"),
        # A candidate may only be promoted once.
        UniqueConstraint("evidence_id", name="uq_discovery_candidates_evidence"),
        Index("ix_discovery_candidates_run", "run_id", "created_at"),
        Index("ix_discovery_candidates_inquiry", "inquiry_id"),
        Index("ix_discovery_candidates_inquiry_state", "inquiry_id", "state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inquiry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="CASCADE")
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("research_runs.id", ondelete="SET NULL"), nullable=True
    )
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("source_providers.id", ondelete="SET NULL"), nullable=True
    )
    provider_code: Mapped[str] = mapped_column(String(64))
    provider_mode: Mapped[str] = mapped_column(String(16))
    source_category: Mapped[str] = mapped_column(String(32))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str] = mapped_column(String(300))
    canonical_url: Mapped[str | None] = mapped_column(String(500))
    captured_text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    source_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    usage_note: Mapped[str | None] = mapped_column(String(500))
    # 社区信号（赞/评论/权威等级/内容类型），仅用于展示，不参与证据判定。
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)
    state: Mapped[str] = mapped_column(String(16), default="PENDING")
    decided_by: Mapped[str | None] = mapped_column(String(80))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set when accepted; the promoted evidence row.
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
