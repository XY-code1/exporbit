"""Product catalog and conservative business-context matching.

The heuristic only marks MATCH when the persisted extraction and the product
profile both contain a comparable value. Missing or unverifiable values stay
UNKNOWN; MISMATCH is only used when the two values are explicitly incompatible.
Every AI-produced dimension carries its origin so a later human edit is never
silently overwritten (docs/INQUIRY_WORKSPACE_SPEC.md, module D).
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.audit import LOCAL_ACTOR, AuditRecorder
from app.domains.extraction.repository import InquiryExtractionRepository
from app.domains.inquiry.models import Inquiry
from app.domains.product.models import InquiryProductMatch, Product
from app.domains.product.schemas import (
    DIMENSIONS,
    Confirmation,
    DimensionResult,
    MatchStatus,
    ProductCreate,
    ProductList,
    ProductUpdate,
    ProductMatchCreate,
    ProductMatchList,
    ProductMatchRead,
    ProductMatchUpdate,
    ProductRead,
)

PRODUCT_SEEDS: tuple[dict, ...] = (
    {
        "sku": "TP-E100",
        "name": "TP-E100 标准款 ANC 无线耳机",
        "category": "消费电子 / 耳机",
        "specifications": {"驱动单元": "10mm", "续航": "6 小时", "蓝牙": "5.3", "降噪": "ANC"},
        "moq": 500,
        "capabilities": {
            "oem_odm": True,
            "customization": ["Logo 丝印"],
            "certifications": ["CE（待核实）", "RoHS（待核实）"],
            "delivery": "30 天",
        },
        "is_demo": True,
    },
    {
        "sku": "TP-E200",
        "name": "TP-E200 升级款 ANC 无线耳机",
        "category": "消费电子 / 耳机",
        "specifications": {"驱动单元": "11mm", "续航": "8 小时", "蓝牙": "5.3", "降噪": "ANC 混合"},
        "moq": 1000,
        "capabilities": {
            "oem_odm": True,
            "customization": ["Logo 丝印", "包装定制"],
            "certifications": ["CE（待核实）"],
            "delivery": "45 天",
        },
        "is_demo": True,
    },
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _recompute_overall(dimension_results: dict) -> str:
    statuses = [entry.get("status") for entry in dimension_results.values() if isinstance(entry, dict)]
    if not statuses:
        return "UNKNOWN"
    if any(status == "MISMATCH" for status in statuses):
        return "MISMATCH"
    if all(status == "MATCH" for status in statuses):
        return "MATCH"
    return "UNKNOWN"


def _require_inquiry(session: Session, inquiry_id: UUID) -> Inquiry:
    inquiry = session.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
    return inquiry


def _latest_successful_extraction(session: Session, inquiry_id: UUID) -> dict | None:
    record = InquiryExtractionRepository(session).get_latest(inquiry_id)
    if record is None or record.status != "SUCCESS" or not record.structured_data:
        return None
    return record.structured_data


def evaluate_dimensions(extraction: dict | None, product: Product) -> dict[str, dict]:
    """Compare the first extracted product requirement with a product profile.

    Only explicit value comparisons produce MATCH/MISMATCH; free-text delivery
    and certificate-scope questions stay UNKNOWN for human verification.
    """
    results: dict[str, dict] = {
        dimension: DimensionResult(rationale="尚无可比对的需求或产品资料").model_dump(mode="json")
        for dimension in DIMENSIONS
    }
    if not extraction:
        return results

    products = extraction.get("products") or []
    requirement = products[0] if products else {}
    business = extraction.get("business") or {}

    def value(key: str):
        field = requirement.get(key) or {}
        return field.get("value") if isinstance(field, dict) else None

    def business_value(key: str):
        field = business.get(key) or {}
        return field.get("value") if isinstance(field, dict) else None

    capabilities = product.capabilities or {}
    specifications = product.specifications or {}

    # MOQ
    quantity = value("quantity")
    if quantity is None or product.moq is None:
        results["moq"] = DimensionResult(
            rationale="缺少需求数量或产品 MOQ，无法判断。",
            requirement=None if quantity is None else f"{quantity}",
            capability=None if product.moq is None else f"MOQ {product.moq}",
        ).model_dump(mode="json")
    elif float(quantity) >= product.moq:
        results["moq"] = DimensionResult(
            status="MATCH",
            requirement=f"{quantity} 台",
            capability=f"MOQ {product.moq}",
            rationale="需求数量达到产品 MOQ。",
        ).model_dump(mode="json")
    else:
        results["moq"] = DimensionResult(
            status="MISMATCH",
            requirement=f"{quantity} 台",
            capability=f"MOQ {product.moq}",
            rationale="需求数量低于产品 MOQ。",
        ).model_dump(mode="json")

    # OEM / ODM
    customization = value("customization_requirements") or []
    oem_odm = capabilities.get("oem_odm")
    if oem_odm is None:
        results["oem_odm"] = DimensionResult(
            rationale="产品档案未登记 OEM/ODM 能力。",
            requirement="、".join(customization) if customization else "无定制要求",
        ).model_dump(mode="json")
    elif not customization:
        results["oem_odm"] = DimensionResult(
            status="MATCH",
            requirement="无定制要求",
            capability="支持 OEM/ODM" if oem_odm else "不支持 OEM/ODM",
            rationale="询盘未提出定制要求。",
        ).model_dump(mode="json")
    elif oem_odm:
        results["oem_odm"] = DimensionResult(
            status="MATCH",
            requirement="、".join(customization),
            capability="、".join(capabilities.get("customization") or ["支持定制"]),
            rationale="产品档案标注支持定制。",
        ).model_dump(mode="json")
    else:
        results["oem_odm"] = DimensionResult(
            status="MISMATCH",
            requirement="、".join(customization),
            capability="不支持 OEM/ODM",
            rationale="产品档案标注不支持定制。",
        ).model_dump(mode="json")

    # Specifications
    required_specs = value("specifications") or {}
    if not required_specs or not specifications:
        results["specifications"] = DimensionResult(
            rationale="缺少需求规格或产品规格，无法判断。",
            requirement="、".join(f"{k}: {v}" for k, v in required_specs.items()) or None,
            capability="、".join(f"{k}: {v}" for k, v in specifications.items()) or None,
        ).model_dump(mode="json")
    else:
        matched = [key for key in required_specs if key in specifications]
        requirement_text = "、".join(f"{k}: {v}" for k, v in required_specs.items())
        capability_text = "、".join(f"{k}: {v}" for k, v in specifications.items())
        if len(matched) == len(required_specs):
            results["specifications"] = DimensionResult(
                status="MATCH",
                requirement=requirement_text,
                capability=capability_text,
                rationale="需求规格项均能在产品档案中对应。",
            ).model_dump(mode="json")
        elif matched:
            results["specifications"] = DimensionResult(
                status="UNKNOWN",
                requirement=requirement_text,
                capability=capability_text,
                rationale="仅部分规格可对应，需人工核实。",
            ).model_dump(mode="json")
        else:
            results["specifications"] = DimensionResult(
                status="MISMATCH",
                requirement=requirement_text,
                capability=capability_text,
                rationale="需求规格无法在产品档案中对应。",
            ).model_dump(mode="json")

    # Delivery: free text on the inquiry side, so it is never auto-MATCHED.
    expected_delivery = business_value("expected_delivery")
    delivery = capabilities.get("delivery")
    results["delivery"] = DimensionResult(
        rationale="交期为自由文本或未登记，需人工确认。",
        requirement=expected_delivery,
        capability=delivery,
    ).model_dump(mode="json")

    # Certification
    required_certs = value("certification_requirements") or []
    product_certs = capabilities.get("certifications") or []
    if not required_certs:
        results["certification"] = DimensionResult(
            status="MATCH",
            requirement="无认证要求",
            capability="、".join(product_certs) if product_certs else None,
            rationale="询盘未提出认证要求。",
        ).model_dump(mode="json")
    elif not product_certs:
        results["certification"] = DimensionResult(
            status="MISMATCH",
            requirement="、".join(required_certs),
            capability=None,
            rationale="产品档案未提供认证资料。",
        ).model_dump(mode="json")
    else:
        results["certification"] = DimensionResult(
            status="UNKNOWN",
            requirement="、".join(required_certs),
            capability="、".join(product_certs),
            rationale="需核实认证型号覆盖范围。",
        ).model_dump(mode="json")

    return results


class ProductService:
    def __init__(self, session: Session, request_id: str | None = None):
        self.session = session
        self.audit = AuditRecorder(session)
        self.request_id = request_id

    # -- catalog ------------------------------------------------------------

    def seed_products(self) -> dict[str, Product]:
        products = {row.sku: row for row in self.session.scalars(select(Product))}
        added = False
        for seed in PRODUCT_SEEDS:
            if seed["sku"] in products:
                continue
            product = Product(**seed)
            self.session.add(product)
            products[seed["sku"]] = product
            added = True
        if added:
            self.session.commit()
        return products

    def list_products(self) -> ProductList:
        self.seed_products()
        rows = self.session.scalars(select(Product).where(Product.status == "ACTIVE").order_by(Product.sku))
        return ProductList(items=[ProductRead.model_validate(row) for row in rows])

    def create_product(self, payload: ProductCreate) -> ProductRead:
        if self.session.scalar(select(Product.id).where(Product.sku == payload.sku)):
            raise AppError("PRODUCT_SKU_EXISTS", "Product SKU already exists", 409, {"sku": payload.sku})
        product = Product(**payload.model_dump())
        self.session.add(product)
        self.session.flush()
        self.audit.record(
            action="PRODUCT_CREATED",
            entity_type="product",
            entity_id=product.id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            after={"sku": product.sku, "name": product.name, "is_demo": product.is_demo},
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(product)
        return ProductRead.model_validate(product)

    def get_product(self, product_id: UUID) -> Product:
        product = self.session.get(Product, product_id)
        if product is None:
            raise AppError("PRODUCT_NOT_FOUND", "Product not found", 404, {"product_id": str(product_id)})
        return product

    # -- matches ------------------------------------------------------------

    def _to_match_read(self, match: InquiryProductMatch) -> ProductMatchRead:
        return ProductMatchRead(
            id=match.id,
            inquiry_id=match.inquiry_id,
            product=ProductRead.model_validate(self.session.get(Product, match.product_id)),
            overall_status=match.overall_status,
            dimension_results={
                key: DimensionResult(**(value if isinstance(value, dict) else {}))
                for key, value in (match.dimension_results or {}).items()
            },
            rationale=match.rationale,
            is_primary=match.is_primary,
            confirmation=match.confirmation,
            origin=match.origin,
            confirmed_by=match.confirmed_by,
            revision=match.revision,
            created_at=match.created_at,
            updated_at=match.updated_at,
        )

    def list_matches(self, inquiry_id: UUID) -> ProductMatchList:
        _require_inquiry(self.session, inquiry_id)
        rows = self.session.scalars(
            select(InquiryProductMatch)
            .where(InquiryProductMatch.inquiry_id == inquiry_id)
            .order_by(InquiryProductMatch.is_primary.desc(), InquiryProductMatch.created_at.asc())
        )
        return ProductMatchList(items=[self._to_match_read(row) for row in rows])

    def add_match(self, inquiry_id: UUID, payload: ProductMatchCreate) -> ProductMatchRead:
        _require_inquiry(self.session, inquiry_id)
        self.seed_products()
        if payload.product_id is not None:
            product = self.get_product(payload.product_id)
        else:
            product = self.session.scalar(select(Product).where(Product.sku == payload.sku))
            if product is None:
                raise AppError("PRODUCT_NOT_FOUND", "Product not found", 404, {"sku": payload.sku})
        existing = self.session.scalar(
            select(InquiryProductMatch).where(
                InquiryProductMatch.inquiry_id == inquiry_id,
                InquiryProductMatch.product_id == product.id,
            )
        )
        if existing is not None:
            raise AppError(
                "MATCH_EXISTS",
                "Product is already a candidate for this inquiry",
                409,
                {"match_id": str(existing.id)},
            )
        extraction = _latest_successful_extraction(self.session, inquiry_id)
        dimension_results = evaluate_dimensions(extraction, product)
        match = InquiryProductMatch(
            inquiry_id=inquiry_id,
            product_id=product.id,
            overall_status=_recompute_overall(dimension_results),
            dimension_results=dimension_results,
            rationale="由最新一次成功 AI 提取自动判断；UNKNOWN 需人工核实。",
            is_primary=payload.is_primary,
            confirmation="PENDING",
            origin="AI",
        )
        self.session.add(match)
        if payload.is_primary:
            self.session.execute(
                update(InquiryProductMatch)
                .where(InquiryProductMatch.inquiry_id == inquiry_id, InquiryProductMatch.id != match.id)
                .values(is_primary=False)
            )
        self.session.commit()
        self.session.refresh(match)
        return self._to_match_read(match)

    def update_match(
        self,
        inquiry_id: UUID,
        match_id: UUID,
        payload: ProductMatchUpdate,
        expected_revision: int,
        actor: str = "local-user",
    ) -> ProductMatchRead:
        _require_inquiry(self.session, inquiry_id)
        match = self.session.get(InquiryProductMatch, match_id)
        if match is None or match.inquiry_id != inquiry_id:
            raise AppError("MATCH_NOT_FOUND", "Product match not found", 404, {"match_id": str(match_id)})

        values: dict = {"revision": expected_revision + 1, "origin": "HUMAN", "updated_at": _now()}
        dimension_results = dict(match.dimension_results or {})
        if payload.dimension is not None:
            if payload.dimension not in DIMENSIONS:
                raise AppError(
                    "DIMENSION_INVALID", "Unsupported matching dimension", 400, {"dimension": payload.dimension}
                )
            if payload.status is None and payload.note is None:
                raise AppError("DIMENSION_STATUS_REQUIRED", "dimension update requires status or note", 400)
            current = dict(dimension_results.get(payload.dimension) or {})
            if payload.status is not None:
                current["status"] = payload.status
            if payload.note is not None:
                current["rationale"] = payload.note
            current["origin"] = "HUMAN"
            current["updated_by"] = payload.confirmed_by or actor
            current["updated_at"] = _now().isoformat()
            dimension_results[payload.dimension] = current
            values["dimension_results"] = dimension_results
            values["overall_status"] = _recompute_overall(dimension_results)
        if payload.rationale is not None:
            values["rationale"] = payload.rationale
        if payload.is_primary is not None:
            values["is_primary"] = payload.is_primary
        if payload.confirmation is not None:
            if payload.confirmation not in {"PENDING", "CONFIRMED", "REJECTED"}:
                raise AppError("CONFIRMATION_INVALID", "Unsupported confirmation state", 400)
            values["confirmation"] = payload.confirmation
            if payload.confirmation == "CONFIRMED":
                values["confirmed_by"] = payload.confirmed_by or actor

        stmt = (
            update(InquiryProductMatch)
            .where(InquiryProductMatch.id == match_id, InquiryProductMatch.revision == expected_revision)
            .values(**values)
            .returning(InquiryProductMatch.id)
        )
        if not self.session.scalar(stmt):
            self.session.rollback()
            raise AppError(
                "REVISION_CONFLICT",
                "Product match was modified by another request",
                409,
                {"expected_revision": expected_revision},
            )
        if payload.is_primary:
            self.session.execute(
                update(InquiryProductMatch)
                .where(InquiryProductMatch.inquiry_id == inquiry_id, InquiryProductMatch.id != match_id)
                .values(is_primary=False)
            )
        self.session.commit()
        match = self.session.get(InquiryProductMatch, match_id)
        return self._to_match_read(match)

    def reevaluate_match(self, inquiry_id: UUID, match_id: UUID) -> ProductMatchRead:
        """Recompute AI-owned dimensions from the latest successful extraction.

        Dimensions were only evaluated once at `add_match`, so a later
        re-extraction left matches stale. Human-edited dimensions
        (`origin == HUMAN`) are preserved: a re-run must never silently discard
        a person's verification (docs/INQUIRY_WORKSPACE_SPEC.md D.10).
        """
        _require_inquiry(self.session, inquiry_id)
        match = self.session.get(InquiryProductMatch, match_id)
        if match is None or match.inquiry_id != inquiry_id:
            raise AppError("MATCH_NOT_FOUND", "Product match not found", 404, {"match_id": str(match_id)})

        product = self.get_product(match.product_id)
        extraction = _latest_successful_extraction(self.session, inquiry_id)
        proposal = evaluate_dimensions(extraction, product)

        current = dict(match.dimension_results or {})
        merged: dict = {}
        for dimension in DIMENSIONS:
            existing = current.get(dimension)
            if isinstance(existing, dict) and existing.get("origin") == "HUMAN":
                merged[dimension] = existing
                continue
            merged[dimension] = proposal.get(dimension, existing)
        # Keep any unknown historical dimension keys instead of dropping them.
        for key, value in current.items():
            merged.setdefault(key, value)

        match.dimension_results = merged
        match.overall_status = _recompute_overall(merged)
        match.updated_at = _now()
        self.session.commit()
        self.session.refresh(match)
        return self._to_match_read(match)

    # -- profile maintenance ----------------------------------------------

    def update_product(self, product_id: UUID, payload: ProductUpdate) -> ProductRead:
        product = self.get_product(product_id)
        before = {
            "sku": product.sku,
            "name": product.name,
            "category": product.category,
            "moq": product.moq,
            "status": product.status,
            "is_demo": product.is_demo,
        }
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(product, field, value)
        product.revision += 1
        self.session.flush()
        self.audit.record(
            action="PRODUCT_UPDATED",
            entity_type="product",
            entity_id=product.id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            before=before,
            after={
                "sku": product.sku,
                "name": product.name,
                "category": product.category,
                "moq": product.moq,
                "status": product.status,
                "is_demo": product.is_demo,
            },
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(product)
        return ProductRead.model_validate(product)

    def delete_product(self, product_id: UUID) -> None:
        product = self.get_product(product_id)
        self.session.delete(product)
        self.session.flush()
        self.audit.record(
            action="PRODUCT_DELETED",
            entity_type="product",
            entity_id=product.id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            before={"sku": product.sku, "name": product.name},
            request_id=self.request_id,
        )
        self.session.commit()

    def import_products(self, csv_text: str) -> dict:
        """CSV 批量建档。

        表头：sku,name,category,moq,specifications,oem_odm,customization,certifications,delivery,is_demo
        列表用 `;` 分隔，规格用 `键:值;键:值`。已存在的 SKU 跳过，不覆盖人工资料。
        """
        reader = csv.DictReader(io.StringIO(csv_text or ""))
        created, skipped, errors = 0, [], []
        for row_number, row in enumerate(reader, start=2):
            sku = (row.get("sku") or "").strip()
            name = (row.get("name") or "").strip()
            if not sku or not name:
                errors.append({"row": row_number, "reason": "缺少 sku 或 name"})
                continue
            if self.session.scalar(select(Product.id).where(Product.sku == sku)):
                skipped.append(sku)
                continue
            try:
                moq_raw = (row.get("moq") or "").strip()
                product = Product(
                    sku=sku,
                    name=name,
                    category=(row.get("category") or "").strip() or None,
                    specifications=_parse_specifications(row.get("specifications") or ""),
                    moq=int(moq_raw) if moq_raw else None,
                    capabilities={
                        "oem_odm": _parse_bool(row.get("oem_odm")),
                        "customization": _split_list(row.get("customization")),
                        "certifications": _split_list(row.get("certifications")),
                        "delivery": (row.get("delivery") or "").strip() or None,
                    },
                    status="ACTIVE",
                    is_demo=_parse_bool(row.get("is_demo")),
                )
            except (TypeError, ValueError) as exc:
                errors.append({"row": row_number, "sku": sku, "reason": str(exc)})
                continue
            self.session.add(product)
            self.session.flush()
            self.audit.record(
                action="PRODUCT_CREATED",
                entity_type="product",
                entity_id=product.id,
                actor_id=LOCAL_ACTOR,
                actor_type="HUMAN",
                after={"sku": product.sku, "name": product.name, "origin": "csv_import"},
                request_id=self.request_id,
            )
            created += 1
        self.session.commit()
        return {"created": created, "skipped": skipped, "errors": errors}

    def delete_match(self, inquiry_id: UUID, match_id: UUID) -> None:
        _require_inquiry(self.session, inquiry_id)
        match = self.session.get(InquiryProductMatch, match_id)
        if match is None or match.inquiry_id != inquiry_id:
            raise AppError("MATCH_NOT_FOUND", "Product match not found", 404, {"match_id": str(match_id)})
        self.session.delete(match)
        self.session.commit()


def _parse_specifications(raw: str) -> dict:
    result: dict[str, str] = {}
    for item in (raw or "").split(";"):
        if not item.strip() or ":" not in item:
            continue
        key, value = item.split(":", 1)
        if key.strip():
            result[key.strip()] = value.strip()
    return result


def _split_list(raw: str) -> list[str]:
    return [item.strip() for item in (raw or "").split(";") if item.strip()]


def _parse_bool(raw: str | None) -> bool:
    return (raw or "").strip().lower() in {"1", "true", "yes", "y", "是"}
