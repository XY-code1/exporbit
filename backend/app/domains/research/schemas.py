"""Knowledge research contracts.

A research result is never presented as complete when a provider failed:
`status` distinguishes SUCCESS / PARTIAL_SUCCESS / FAILED, and every provider
outcome is listed individually.
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

QuestionStatus = Literal["OPEN", "RESEARCHING", "ANSWERED", "DISMISSED"]
Origin = Literal["AI", "HUMAN"]
RunStatus = Literal["RUNNING", "SUCCESS", "PARTIAL_SUCCESS", "FAILED"]
CandidateState = Literal["PENDING", "ACCEPTED", "REJECTED"]
ProviderMode = Literal["LIVE", "MANUAL", "DEMO", "PLANNED"]
SourceCategory = Literal["CUSTOMER_INQUIRY", "ENTERPRISE", "ZHIHU", "OFFICIAL", "OVERSEAS"]


class BusinessQuestionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=2000)
    origin: Origin = "HUMAN"

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("question text must not be blank")
        return stripped


class BusinessQuestionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None = Field(default=None, min_length=1, max_length=2000)
    status: QuestionStatus | None = None
    sort_order: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def require_one_change(self):
        if self.text is None and self.status is None and self.sort_order is None:
            raise ValueError("at least one field must be provided")
        return self


class BusinessQuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    inquiry_id: UUID
    text: str
    status: QuestionStatus
    origin: Origin
    sort_order: int
    revision: int
    created_at: datetime
    updated_at: datetime


class BusinessQuestionList(BaseModel):
    items: list[BusinessQuestionRead]


class ProviderOutcome(BaseModel):
    """One provider's result inside a run."""

    provider_code: str
    provider_mode: ProviderMode
    status: Literal["SUCCEEDED", "UNAVAILABLE", "SKIPPED"]
    error_code: str | None = None
    candidate_count: int = 0
    is_demo: bool = False


class DiscoveryCandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    inquiry_id: UUID
    run_id: UUID | None
    provider_code: str
    provider_mode: ProviderMode
    source_category: SourceCategory
    is_demo: bool
    title: str
    canonical_url: str | None
    captured_text: str
    content_hash: str
    source_published_at: datetime | None
    usage_note: str | None
    meta: dict = Field(default_factory=dict)
    state: CandidateState
    decided_by: str | None
    decided_at: datetime | None
    evidence_id: UUID | None
    created_at: datetime


class DiscoveryCandidateList(BaseModel):
    items: list[DiscoveryCandidateRead]


class ResearchRunRead(BaseModel):
    id: UUID
    inquiry_id: UUID
    question_id: UUID | None
    query: str
    status: RunStatus
    provider_count: int
    succeeded_count: int
    failed_count: int
    provider_results: list[ProviderOutcome]
    started_at: datetime
    finished_at: datetime | None
    candidates: list[DiscoveryCandidateRead] = Field(default_factory=list)


class ResearchRunList(BaseModel):
    items: list[ResearchRunRead]


class ResearchRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: UUID | None = None
    query: str | None = Field(default=None, max_length=2000)
    # Omitted means "every enabled provider that has an executable adapter".
    provider_codes: list[str] | None = Field(default=None, max_length=10)

    @model_validator(mode="after")
    def require_target(self):
        if self.question_id is None and not (self.query and self.query.strip()):
            raise ValueError("either question_id or query is required")
        return self


class CandidateDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["ACCEPTED", "REJECTED"]
    decided_by: str | None = Field(default=None, max_length=80)
    # Only applies on acceptance; the snapshot itself is never editable here.
    credibility_status: Literal[
        "CONFIRMED", "INFERRED", "NEEDS_CONFIRMATION", "INSUFFICIENT_DATA", "UNAVAILABLE"
    ] = "NEEDS_CONFIRMATION"
