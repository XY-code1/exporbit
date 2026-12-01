"""Cross-inquiry product intelligence contracts.

Read-only aggregates. Every number is a count of stored rows, never an
inference: a product with no matches is reported with zeros rather than
dropped, and requirement themes only count values whose information status is
CONFIRMED or INFERRED.
"""
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.product.schemas import DIMENSIONS


class DimensionGap(BaseModel):
    match: int = 0
    mismatch: int = 0
    unknown: int = 0

    @property
    def gap(self) -> int:
        return self.mismatch + self.unknown


class ProductIntelligenceSummary(BaseModel):
    product_id: UUID
    sku: str
    name: str
    category: str | None = None
    moq: int | None = None
    is_demo: bool = False
    inquiry_count: int = 0
    match_status_counts: dict[str, int] = Field(default_factory=dict)
    confirmation_counts: dict[str, int] = Field(default_factory=dict)
    primary_count: int = 0
    dimension_gaps: dict[str, DimensionGap] = Field(default_factory=dict)
    focus_dimensions: list[str] = Field(default_factory=list)


class ProductIntelligenceSummaryList(BaseModel):
    items: list[ProductIntelligenceSummary]


class DemandThemeValue(BaseModel):
    value: str
    inquiry_count: int


class SpecificationTheme(BaseModel):
    key: str
    inquiry_count: int
    values: list[DemandThemeValue]


class DemandThemes(BaseModel):
    inquiry_count: int
    analyzed_inquiry_count: int
    product_requirement_count: int
    specification_themes: list[SpecificationTheme]
    certification_requirements: list[DemandThemeValue]
    customization_requirements: list[DemandThemeValue]
    target_markets: list[DemandThemeValue]


__all__ = [
    "DIMENSIONS",
    "DemandThemeValue",
    "DemandThemes",
    "DimensionGap",
    "ProductIntelligenceSummary",
    "ProductIntelligenceSummaryList",
    "SpecificationTheme",
]
