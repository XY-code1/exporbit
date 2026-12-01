"""Communication studio aggregates.

Versions are immutable: generation and manual saves always insert a new row,
and restoring an old version creates another new version based on it
(docs/INQUIRY_WORKSPACE_SPEC.md, module H). `communications.current_version_id`
points at the version currently loaded in the editor.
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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base, optimistic_revision


class Communication(Base):
    __tablename__ = "communications"
    __table_args__ = (
        CheckConstraint("status IN ('DRAFT','SAVED','FINAL_CONFIRMED')", name="ck_communications_status"),
        Index("ix_communications_inquiry", "inquiry_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inquiry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(64), default="澄清需求并推进报价")
    status: Mapped[str] = mapped_column(String(16), default="DRAFT")
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__ = optimistic_revision(revision)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CommunicationVersion(Base):
    __tablename__ = "communication_versions"
    __table_args__ = (
        UniqueConstraint("communication_id", "version_number", name="uq_communication_version_number"),
        CheckConstraint("version_number >= 1", name="ck_communication_versions_number_positive"),
        CheckConstraint("origin IN ('AI','HUMAN')", name="ck_communication_versions_origin"),
        CheckConstraint("length(trim(body)) > 0", name="ck_communication_versions_body_not_empty"),
        Index("ix_communication_versions_communication", "communication_id", "version_number"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    communication_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("communications.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(String(16))
    tone: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str | None] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    key_points: Mapped[list] = mapped_column(JSONB, default=list)
    unconfirmed_items: Mapped[list] = mapped_column(JSONB, default=list)
    origin: Mapped[str] = mapped_column(String(16), default="HUMAN")
    created_by: Mapped[str | None] = mapped_column(String(80))
    based_on_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
