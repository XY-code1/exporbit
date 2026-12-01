"""Business action contracts (Stage 4)."""
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel

ActionObject = Literal["CUSTOMER_INQUIRY", "INTERNAL_VERIFY", "DEFER"]


class BusinessActionCreate(BaseModel):
    insight_id: UUID
    title: str
    rationale: Optional[str] = None
    priority: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    action_object: Optional[ActionObject] = None
    origin: Literal["AI", "HUMAN"] = "AI"


class BusinessActionUpdate(BaseModel):
    title: Optional[str] = None
    rationale: Optional[str] = None
    status: Optional[Literal["PENDING", "CONFIRMED", "DISMISSED", "NEEDS_REVIEW"]] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None
    action_object: Optional[ActionObject] = None


class InsightRef(BaseModel):
    id: UUID
    statement: str
    status: str
    origin: str


class BusinessActionRead(BaseModel):
    id: UUID
    inquiry_id: UUID
    insight_id: UUID
    title: str
    rationale: Optional[str]
    status: Literal["PENDING", "CONFIRMED", "DISMISSED", "NEEDS_REVIEW"]
    priority: Literal["LOW", "MEDIUM", "HIGH"]
    action_object: Optional[ActionObject]
    owner_id: Optional[str]
    origin: Literal["AI", "HUMAN"]
    confirmed_at: Optional[datetime]
    revision: int
    insight: InsightRef
    created_at: datetime
    updated_at: datetime


class BusinessActionList(BaseModel):
    items: list[BusinessActionRead]
