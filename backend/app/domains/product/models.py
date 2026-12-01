"""Product catalog and inquiry-to-product matching aggregates.

Rules from docs/DATA_MODEL_DESIGN.md and docs/INQUIRY_WORKSPACE_SPEC.md:
- `products.sku` is unique; matches are unique per `(inquiry_id, product_id)`.
- Matching dimensions only use MATCH / MISMATCH / UNKNOWN; missing key fields
  are never promoted to MATCH.
- Human edits bump `revision` and are never overwritten by later AI proposals.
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


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE','INACTIVE')", name="ck_products_status"),
        CheckConstraint("moq IS NULL OR moq >= 0", name="ck_products_moq_nonnegative"),
        Index("ix_products_status", "status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(80))
    specifications: Mapped[dict] = mapped_column(JSONB, default=dict)
    moq: Mapped[int | None] = mapped_column(Integer)
    capabilities: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__ = optimistic_revision(revision)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class InquiryProductMatch(Base):
    __tablename__ = "inquiry_product_matches"
    __table_args__ = (
        UniqueConstraint("inquiry_id", "product_id", name="uq_inquiry_product_match"),
        CheckConstraint(
            "overall_status IN ('MATCH','MISMATCH','UNKNOWN')", name="ck_inquiry_product_matches_overall",
        ),
        CheckConstraint(
            "confirmation IN ('PENDING','CONFIRMED','REJECTED')", name="ck_inquiry_product_matches_confirmation",
        ),
        CheckConstraint("origin IN ('AI','HUMAN')", name="ck_inquiry_product_matches_origin"),
        Index("ix_inquiry_product_matches_inquiry", "inquiry_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inquiry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inquiries.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), index=True
    )
    overall_status: Mapped[str] = mapped_column(String(16), default="UNKNOWN")
    dimension_results: Mapped[dict] = mapped_column(JSONB, default=dict)
    rationale: Mapped[str | None] = mapped_column(Text)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmation: Mapped[str] = mapped_column(String(16), default="PENDING")
    origin: Mapped[str] = mapped_column(String(16), default="AI")
    confirmed_by: Mapped[str | None] = mapped_column(String(80))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    __mapper_args__ = optimistic_revision(revision)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
