"""Customer intelligence contracts.

Every background field exposes value + status + origin + source. There is no
risk score field anywhere in this module by design
(docs/PRODUCT_DECISIONS_V1.0.md item 10).
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.customer.models import PROFILE_FIELDS

InformationStatus = Literal["CONFIRMED", "INFERRED", "NEEDS_CONFIRMATION", "INSUFFICIENT_DATA", "UNAVAILABLE"]
Origin = Literal["AI", "HUMAN"]
SourceCategory = Literal["CUSTOMER_INQUIRY", "ENTERPRISE", "ZHIHU", "OFFICIAL", "OVERSEAS"]
RiskCategory = Literal[
    "IDENTITY_UNVERIFIED",
    "CONTACT_INCONSISTENT",
    "INTENT_UNCLEAR",
    "PAYMENT_TERMS_UNUSUAL",
    "VOLUME_IMPLAUSIBLE",
    "SOURCE_CONFLICT",
    "INSUFFICIENT_INFORMATION",
]
RiskSeverity = Literal["INFO", "ATTENTION", "HIGH_ATTENTION"]
RiskAssessment = Literal["UNASSESSED", "SIGNALS_FOUND", "NO_SIGNALS_FOUND"]
Acknowledgement = Literal["OPEN", "ACKNOWLEDGED", "DISMISSED"]


class ProfileField(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str | None = None
    status: InformationStatus = "INSUFFICIENT_DATA"
    origin: Origin = "AI"
    source_category: SourceCategory | None = None
    source_ref: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)
    updated_by: str | None = Field(default=None, max_length=80)
    updated_at: datetime | None = None

    @model_validator(mode="after")
    def normalize_missing(self):
        # A field with no value must never claim to be a confirmed fact.
        if self.value is None:
            if self.status not in {"INSUFFICIENT_DATA", "UNAVAILABLE"}:
                self.status = "INSUFFICIENT_DATA"
            self.source_category = None
            self.source_ref = None
        return self


class EntityCandidate(BaseModel):
    """A same-name entity awaiting a human choice (spec E.8)."""

    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=255)
    country: str | None = Field(default=None, max_length=80)
    website: str | None = Field(default=None, max_length=500)
    source_category: SourceCategory | None = None
    source_ref: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)


class RiskSignalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    category: RiskCategory
    severity: RiskSeverity
    summary: str
    source_category: SourceCategory | None
    source_ref: str | None
    evidence_id: UUID | None
    origin: Origin
    acknowledgement: Acknowledgement
    acknowledged_by: str | None
    created_at: datetime


class RiskSignalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: RiskCategory
    severity: RiskSeverity = "ATTENTION"
    summary: str = Field(min_length=1, max_length=2000)
    source_category: SourceCategory | None = None
    source_ref: str | None = Field(default=None, max_length=500)
    evidence_id: UUID | None = None

    @field_validator("summary")
    @classmethod
    def strip_summary(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("summary must not be blank")
        return stripped


class RiskSignalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    acknowledgement: Acknowledgement
    acknowledged_by: str | None = Field(default=None, max_length=80)


class CustomerProfileRead(BaseModel):
    id: UUID
    inquiry_id: UUID
    customer_id: UUID | None
    fields: dict[str, ProfileField]
    risk_assessment: RiskAssessment
    risk_note: str | None
    entity_candidates: list[EntityCandidate]
    risk_signals: list[RiskSignalRead]
    # Fields still lacking a usable value, so the UI can ask for exactly what is
    # missing instead of showing an empty panel (spec E.7).
    missing_fields: list[str]
    human_edited_fields: list[str]
    revision: int
    created_at: datetime
    updated_at: datetime


class ProfileFieldEdit(BaseModel):
    """One human correction. Always stored with origin=HUMAN."""

    model_config = ConfigDict(extra="forbid")
    value: str | None = Field(default=None, max_length=2000)
    status: InformationStatus = "CONFIRMED"
    source_category: SourceCategory | None = None
    source_ref: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("value", "source_ref", "note")
    @classmethod
    def strip_text(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def normalize_missing(self):
        if self.value is None and self.status not in {"INSUFFICIENT_DATA", "UNAVAILABLE"}:
            self.status = "INSUFFICIENT_DATA"
        return self


class CustomerProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: dict[str, ProfileFieldEdit] | None = None
    risk_note: str | None = Field(default=None, max_length=2000)
    selected_candidate: str | None = Field(default=None, max_length=255)

    @field_validator("fields")
    @classmethod
    def validate_field_names(cls, value):
        if value is None:
            return value
        if not value:
            raise ValueError("fields must not be empty when provided")
        unknown = sorted(set(value) - set(PROFILE_FIELDS))
        if unknown:
            raise ValueError(f"unknown profile fields: {', '.join(unknown)}")
        return value

    @model_validator(mode="after")
    def require_one_change(self):
        if self.fields is None and self.risk_note is None and self.selected_candidate is None:
            raise ValueError("at least one field must be provided")
        return self
