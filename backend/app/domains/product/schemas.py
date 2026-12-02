"""Product catalog and matching contracts.

Matching dimensions only ever expose MATCH / MISMATCH / UNKNOWN. A dimension
without a comparable requirement or capability is persisted as UNKNOWN.
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

MatchStatus = Literal["MATCH", "MISMATCH", "UNKNOWN"]
Confirmation = Literal["PENDING", "CONFIRMED", "REJECTED"]
Origin = Literal["AI", "HUMAN"]

DIMENSIONS = ("specifications", "moq", "oem_odm", "delivery", "certification")


class DimensionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: MatchStatus = "UNKNOWN"
    requirement: str | None = None
    capability: str | None = None
    rationale: str | None = None
    origin: Origin = "AI"
    updated_by: str | None = None
    updated_at: datetime | None = None


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    sku: str
    name: str
    category: str | None
    specifications: dict
    moq: int | None
    capabilities: dict
    status: str
    is_demo: bool
    revision: int
    created_at: datetime
    updated_at: datetime


class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=80)
    specifications: dict = Field(default_factory=dict)
    moq: int | None = Field(default=None, ge=0)
    capabilities: dict = Field(default_factory=dict)
    is_demo: bool = False


class ProductImportRequest(BaseModel):
    """CSV 文本导入产品档案。"""
    csv: str = Field(min_length=1)


class ProductList(BaseModel):
    items: list[ProductRead]


class ProductUpdate(BaseModel):
    """人工维护产品档案。字段留空表示不修改。"""
    sku: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=80)
    specifications: dict | None = None
    moq: int | None = Field(default=None, ge=0)
    capabilities: dict | None = None
    status: Literal["ACTIVE", "INACTIVE"] | None = None
    is_demo: bool | None = None


class ProductMatchCreate(BaseModel):
    product_id: UUID | None = None
    sku: str | None = Field(default=None, max_length=64)
    is_primary: bool = False

    @model_validator(mode="after")
    def require_product_ref(self):
        if (self.product_id is None) == (self.sku is None):
            raise ValueError("exactly one of product_id or sku is required")
        return self


class ProductMatchUpdate(BaseModel):
    dimension: str | None = Field(default=None, max_length=40)
    status: MatchStatus | None = None
    note: str | None = Field(default=None, max_length=1000)
    rationale: str | None = Field(default=None, max_length=2000)
    is_primary: bool | None = None
    confirmation: Confirmation | None = None
    confirmed_by: str | None = Field(default=None, max_length=80)


class ProductMatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    inquiry_id: UUID
    product: ProductRead
    overall_status: MatchStatus
    dimension_results: dict[str, DimensionResult]
    rationale: str | None
    is_primary: bool
    confirmation: Confirmation
    origin: Origin
    confirmed_by: str | None
    revision: int
    created_at: datetime
    updated_at: datetime


class ProductMatchList(BaseModel):
    items: list[ProductMatchRead]


class ProductImportResult(BaseModel):
    created: int = 0
    skipped: list[str] = Field(default_factory=list)
    errors: list[dict] = Field(default_factory=list)
