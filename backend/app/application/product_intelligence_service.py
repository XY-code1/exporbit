"""Cross-inquiry product intelligence (read-only).

Answers questions a single inquiry cannot: how much demand a product attracts,
which matching dimensions repeatedly fail (i.e. which capabilities the catalog is
missing), and which specification / certification requirements recur.

Design bounds:
- No new tables, no migration, no business writes. `summary()` seeds the demo
  catalog exactly like `ProductService.list_products` does, so an empty database
  still reports the catalogue rather than an empty list.
- Counts are facts about stored rows. A product with no matches is reported with
  zeros, never omitted.
- Requirement themes only count values whose information status is CONFIRMED or
  INFERRED; NEEDS_CONFIRMATION / INSUFFICIENT_DATA are excluded so an unconfirmed
  value is never presented as demand.
- Themes scan *every* product requirement in an extraction, not just the first.
  `ProductService.evaluate_dimensions` intentionally compares only the primary
  requirement; this view must not inherit that blind spot.
"""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.product_service import ProductService
from app.domains.extraction.repository import InquiryExtractionRepository
from app.domains.inquiry.models import Inquiry
from app.domains.product.intelligence_schemas import (
    DemandThemeValue,
    DemandThemes,
    DimensionGap,
    ProductIntelligenceSummary,
    ProductIntelligenceSummaryList,
    SpecificationTheme,
)
from app.domains.product.models import InquiryProductMatch, Product
from app.domains.product.schemas import DIMENSIONS

_USABLE_STATUSES = frozenset({"CONFIRMED", "INFERRED"})
_MATCH_STATUSES = ("MATCH", "MISMATCH", "UNKNOWN")
_CONFIRMATIONS = ("PENDING", "CONFIRMED", "REJECTED")


def _status_of(field: object) -> str | None:
    """Read a V2 StatusValue-shaped field without importing the schema."""
    if not isinstance(field, dict):
        return None
    status = field.get("status")
    return status if isinstance(status, str) else None


def _value_of(field: object):
    if not isinstance(field, dict):
        return None
    return field.get("value")


def _list_value(field: object) -> list[str]:
    if _status_of(field) not in _USABLE_STATUSES:
        return []
    value = _value_of(field)
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item]


class ProductIntelligenceService:
    def __init__(self, session: Session):
        self.session = session

    # -- per-product aggregates ---------------------------------------------

    def summary(self) -> ProductIntelligenceSummaryList:
        ProductService(self.session).seed_products()
        products = list(self.session.scalars(select(Product).order_by(Product.sku)).all())
        matches = list(
            self.session.scalars(
                select(InquiryProductMatch).order_by(InquiryProductMatch.created_at)
            ).all()
        )

        by_product: dict[UUID, list[InquiryProductMatch]] = defaultdict(list)
        for match in matches:
            by_product[match.product_id].append(match)

        items: list[ProductIntelligenceSummary] = []
        for product in products:
            rows = by_product.get(product.id, [])
            gaps = {dimension: DimensionGap() for dimension in DIMENSIONS}
            for row in rows:
                results = row.dimension_results or {}
                for dimension in DIMENSIONS:
                    entry = results.get(dimension)
                    status = entry.get("status") if isinstance(entry, dict) else None
                    if status == "MATCH":
                        gaps[dimension].match += 1
                    elif status == "MISMATCH":
                        gaps[dimension].mismatch += 1
                    elif status == "UNKNOWN":
                        gaps[dimension].unknown += 1

            focus = [
                dimension
                for dimension, gap in sorted(gaps.items(), key=lambda item: (-item[1].gap, item[0]))
                if gap.gap > 0
            ]

            items.append(
                ProductIntelligenceSummary(
                    product_id=product.id,
                    sku=product.sku,
                    name=product.name,
                    category=product.category,
                    moq=product.moq,
                    is_demo=product.is_demo,
                    inquiry_count=len({row.inquiry_id for row in rows}),
                    match_status_counts={
                        status: sum(1 for row in rows if row.overall_status == status)
                        for status in _MATCH_STATUSES
                    },
                    confirmation_counts={
                        state: sum(1 for row in rows if row.confirmation == state)
                        for state in _CONFIRMATIONS
                    },
                    primary_count=sum(1 for row in rows if row.is_primary),
                    dimension_gaps=gaps,
                    focus_dimensions=focus,
                )
            )

        items.sort(key=lambda item: (-item.inquiry_count, item.sku))
        return ProductIntelligenceSummaryList(items=items)

    # -- recurring demand themes --------------------------------------------

    def demand_themes(self) -> DemandThemes:
        inquiries = list(self.session.scalars(select(Inquiry)).all())
        repository = InquiryExtractionRepository(self.session)

        spec_values: dict[str, dict[str, set[UUID]]] = defaultdict(lambda: defaultdict(set))
        spec_key_inquiries: dict[str, set[UUID]] = defaultdict(set)
        cert_inquiries: dict[str, set[UUID]] = defaultdict(set)
        custom_inquiries: dict[str, set[UUID]] = defaultdict(set)
        market_inquiries: dict[str, set[UUID]] = defaultdict(set)

        analyzed = 0
        requirement_count = 0

        for inquiry in inquiries:
            record = repository.get_latest(inquiry.id)
            if record is None or record.status != "SUCCESS" or not record.structured_data:
                continue
            analyzed += 1
            data = record.structured_data

            for requirement in data.get("products") or []:
                if not isinstance(requirement, dict):
                    continue
                requirement_count += 1

                specifications = _value_of(requirement.get("specifications"))
                if (
                    isinstance(specifications, dict)
                    and _status_of(requirement.get("specifications")) in _USABLE_STATUSES
                ):
                    for key, value in specifications.items():
                        if key is None or value is None:
                            continue
                        spec_values[str(key)][str(value)].add(inquiry.id)
                        spec_key_inquiries[str(key)].add(inquiry.id)

                for value in _list_value(requirement.get("certification_requirements")):
                    cert_inquiries[value].add(inquiry.id)

                for value in _list_value(requirement.get("customization_requirements")):
                    custom_inquiries[value].add(inquiry.id)

            business = data.get("business") or {}
            market = _value_of(business.get("target_market"))
            if market and _status_of(business.get("target_market")) in _USABLE_STATUSES:
                market_inquiries[str(market)].add(inquiry.id)

        themes = [
            SpecificationTheme(
                key=key,
                inquiry_count=len(spec_key_inquiries[key]),
                values=[
                    DemandThemeValue(value=value, inquiry_count=len(ids))
                    for value, ids in sorted(values.items(), key=lambda item: (-len(item[1]), item[0]))
                ],
            )
            for key, values in sorted(spec_values.items())
        ]

        return DemandThemes(
            inquiry_count=len(inquiries),
            analyzed_inquiry_count=analyzed,
            product_requirement_count=requirement_count,
            specification_themes=themes,
            certification_requirements=_theme_values(cert_inquiries),
            customization_requirements=_theme_values(custom_inquiries),
            target_markets=_theme_values(market_inquiries),
        )


def _theme_values(inquiries: dict[str, set[UUID]]) -> list[DemandThemeValue]:
    return [
        DemandThemeValue(value=value, inquiry_count=len(ids))
        for value, ids in sorted(inquiries.items(), key=lambda item: (-len(item[1]), item[0]))
    ]
