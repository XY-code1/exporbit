"""Communication studio contracts.

`CommunicationDraft` is the structured provider output for reply generation. It
must list unconfirmed business terms instead of asserting them.
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Origin = Literal["AI", "HUMAN"]
CommunicationStatus = Literal["DRAFT", "SAVED", "FINAL_CONFIRMED"]

LANGUAGES = ("English", "中文")
TONES = ("Formal Business", "Friendly Professional", "Concise Direct")


class CommunicationVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    communication_id: UUID
    version_number: int
    language: str
    tone: str
    subject: str | None
    body: str
    key_points: list[str]
    unconfirmed_items: list[str]
    origin: Origin
    created_by: str | None
    based_on_version_id: UUID | None
    created_at: datetime


class CommunicationVersionCreate(BaseModel):
    language: str = Field(min_length=1, max_length=16)
    tone: str = Field(min_length=1, max_length=32)
    subject: str | None = Field(default=None, max_length=300)
    body: str = Field(min_length=1, max_length=20_000)
    key_points: list[str] = Field(default_factory=list, max_length=50)
    unconfirmed_items: list[str] = Field(default_factory=list, max_length=50)
    origin: Origin = "HUMAN"
    based_on_version_id: UUID | None = None
    created_by: str | None = Field(default=None, max_length=80)


class CommunicationCreate(BaseModel):
    purpose: str = Field(default="澄清需求并推进报价", max_length=64)


class CommunicationRead(BaseModel):
    id: UUID
    inquiry_id: UUID
    purpose: str
    status: CommunicationStatus
    current_version: CommunicationVersionRead | None = None
    revision: int
    created_at: datetime
    updated_at: datetime


class CommunicationList(BaseModel):
    items: list[CommunicationRead]


class CommunicationVersionList(BaseModel):
    items: list[CommunicationVersionRead]


class CommunicationGenerateRequest(BaseModel):
    language: str = Field(default="English", max_length=16)
    tone: str = Field(default="Formal Business", max_length=32)
    evidence_ids: list[UUID] = Field(default_factory=list, max_length=50)
    insight_ids: list[UUID] = Field(default_factory=list, max_length=50)


class CommunicationDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str | None = Field(default=None, max_length=300)
    body: str = Field(min_length=1, max_length=20_000)
    key_points: list[str] = Field(default_factory=list, max_length=50)
    unconfirmed_items: list[str] = Field(default_factory=list, max_length=50)


class CommunicationDraftRead(BaseModel):
    subject: str | None
    body: str
    key_points: list[str]
    unconfirmed_items: list[str]
    provider: str
    model: str
