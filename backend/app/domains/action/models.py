"""Business action aggregates (Stage 4).

Every action is anchored to an insight of the same inquiry, so the chain
Evidence -> Insight -> Action stays traceable (docs/INQUIRY_WORKSPACE_SPEC.md G).
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base, optimistic_revision


class BusinessAction(Base):
    __tablename__ = "business_actions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','CONFIRMED','DISMISSED','NEEDS_REVIEW')",
            name="ck_business_actions_status",
        ),
        CheckConstraint("priority IN ('LOW','MEDIUM','HIGH')", name="ck_business_actions_priority"),
        CheckConstraint("origin IN ('AI','HUMAN')", name="ck_business_actions_origin"),
        CheckConstraint(
            "action_object IS NULL OR action_object IN ('CUSTOMER_INQUIRY','INTERNAL_VERIFY','DEFER')",
            name="ck_business_actions_object",
        ),
        Index("ix_business_actions_inquiry_created", "inquiry_id", "created_at"),
        Index("ix_business_actions_inquiry_status", "inquiry_id", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inquiry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="CASCADE"), index=True
    )
    insight_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("insights.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    rationale: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    priority: Mapped[str] = mapped_column(String(16), default="MEDIUM")
    action_object: Mapped[str | None] = mapped_column(String(16))
    owner_id: Mapped[str | None] = mapped_column(String(80))
    origin: Mapped[str] = mapped_column(String(16), default="AI")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__ = optimistic_revision(revision)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
