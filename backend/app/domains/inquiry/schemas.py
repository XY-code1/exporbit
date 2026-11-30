from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SourceType = Literal["TEXT", "PDF", "IMAGE", "EML"]
WorkflowStatus = Literal["NEW", "ANALYZING", "NEEDS_INFORMATION", "READY_TO_REPLY", "COMPLETED", "FAILED"]
# Human edits may only express states a person can actually assert. AI-only
# bookkeeping states are not offered here.
HumanFieldStatus = Literal["CONFIRMED", "INFERRED", "NEEDS_CONFIRMATION", "INSUFFICIENT_DATA", "UNAVAILABLE"]

# Fields a user may edit, mirroring extraction FIELD_ORDER.
EDITABLE_FIELDS = (
    "customer_need",
    "quantity",
    "target_market",
    "customization_needs",
    "delivery_timeline",
    "price_terms",
)


class InquiryCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    raw_text: str = Field(min_length=10, max_length=100_000)
    source_type: SourceType = "TEXT"
    customer_name: str | None = Field(default=None, min_length=1, max_length=255)

    @field_validator("subject", "raw_text", "customer_name")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class FieldEdit(BaseModel):
    """One human field edit. Always persisted with `origin=HUMAN` (A2)."""

    model_config = ConfigDict(extra="forbid")

    value: str | None = Field(default=None, max_length=2000)
    status: HumanFieldStatus = "CONFIRMED"
    evidence: str | None = Field(default=None, max_length=300)

    @field_validator("value", "evidence")
    @classmethod
    def strip_text(cls, value):
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @model_validator(mode="after")
    def normalize_missing(self):
        # Clearing a field is a legitimate human action, but it must not be
        # recorded as a confirmed fact.
        if self.value is None:
            if self.status not in {"INSUFFICIENT_DATA", "UNAVAILABLE"}:
                self.status = "INSUFFICIENT_DATA"
            self.evidence = None
        return self


class InquiryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str | None = Field(default=None, min_length=1, max_length=300)
    workflow_status: WorkflowStatus | None = None
    # Field-level human edits. Keys are restricted to EDITABLE_FIELDS so a
    # client cannot invent arbitrary snapshot keys.
    extracted_fields: dict[str, FieldEdit] | None = None

    @field_validator("subject")
    @classmethod
    def strip_subject(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("extracted_fields")
    @classmethod
    def validate_field_names(cls, value):
        if value is None:
            return value
        if not value:
            raise ValueError("extracted_fields must not be empty when provided")
        unknown = sorted(set(value) - set(EDITABLE_FIELDS))
        if unknown:
            raise ValueError(f"unknown editable fields: {', '.join(unknown)}")
        return value


class InquiryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    customer_id: UUID | None
    customer_name: str | None = None
    subject: str
    raw_text: str
    source_type: SourceType
    workflow_status: WorkflowStatus
    extracted_fields: dict
    revision: int
    created_at: datetime
    updated_at: datetime


class InquiryList(BaseModel):
    items: list[InquiryRead]
    next_cursor: str | None = None


class SnapshotField(BaseModel):
    """One Level 1 snapshot field with explicit provenance."""

    name: str
    value: str | None = None
    status: str = "INSUFFICIENT_DATA"
    origin: str | None = None
    evidence: str | None = None


class InquirySnapshot(BaseModel):
    """Server-side Level 1 aggregate (docs/API_DESIGN.md:28).

    Replaces client-side composition so Progressive Intelligence Level 1 has a
    single source of truth. Counts are facts about stored data, never inferred.
    """

    inquiry_id: UUID
    subject: str
    customer_name: str | None = None
    source_type: SourceType
    workflow_status: WorkflowStatus
    revision: int
    fields: list[SnapshotField]
    missing_fields: list[str]
    human_edited_fields: list[str]
    latest_extraction_id: UUID | None = None
    latest_extraction_status: str | None = None
    latest_extraction_at: datetime | None = None
    extraction_count: int = 0
    file_count: int = 0
    failed_file_count: int = 0
    evidence_count: int = 0
    created_at: datetime
    updated_at: datetime
