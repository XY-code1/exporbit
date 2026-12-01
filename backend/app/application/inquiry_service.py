import hashlib
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.audit import LOCAL_ACTOR, AuditRecorder
from app.domains.evidence.models import Evidence
from app.domains.extraction.models import InquiryExtractionRecord
from app.domains.extraction.projection import ORIGIN_HUMAN
from app.domains.inquiry.file_models import InquiryFile
from app.domains.inquiry.models import Customer, Inquiry
from app.domains.inquiry.repository import InquiryRepository
from app.domains.inquiry.schemas import (
    EDITABLE_FIELDS,
    InquiryCreate,
    InquiryList,
    InquiryRead,
    InquirySnapshot,
    InquiryUpdate,
    SnapshotField,
)

_ABSENT_STATUSES = frozenset({"INSUFFICIENT_DATA", "UNAVAILABLE"})


def to_read(model: Inquiry) -> InquiryRead:
    result = InquiryRead.model_validate(model)
    return result.model_copy(update={"customer_name": model.customer.legal_name if model.customer else None})


class InquiryService:
    def __init__(self, session: Session, request_id: str | None = None):
        self.session = session
        self.repo = InquiryRepository(session)
        self.audit = AuditRecorder(session)
        self.request_id = request_id

    def create(self, data: InquiryCreate) -> InquiryRead:
        customer = Customer(legal_name=data.customer_name) if data.customer_name else None
        if customer:
            self.session.add(customer)
            self.session.flush()
        inquiry = Inquiry(
            customer_id=customer.id if customer else None,
            customer=customer,
            subject=data.subject,
            raw_text=data.raw_text,
            source_type=data.source_type,
            workflow_status="NEW",
            extracted_fields={},
            content_hash=hashlib.sha256(data.raw_text.encode("utf-8")).hexdigest(),
        )
        self.repo.add(inquiry)
        # Audit joins this transaction: the commit below persists both or neither.
        self.audit.record(
            action="INQUIRY_CREATED",
            entity_type="inquiry",
            entity_id=inquiry.id,
            inquiry_id=inquiry.id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            after={
                "subject": inquiry.subject,
                "source_type": inquiry.source_type,
                "workflow_status": inquiry.workflow_status,
                "customer_name": data.customer_name,
            },
            request_id=self.request_id,
        )
        self.session.commit()
        return to_read(inquiry)

    def get(self, inquiry_id: UUID) -> InquiryRead:
        return to_read(self._require(inquiry_id))

    def list(self, query: str | None, status: str | None, limit: int, cursor: str | None = None) -> InquiryList:
        try:
            rows, next_cursor = self.repo.list(query, status, limit, cursor)
        except ValueError:
            raise AppError("INVALID_CURSOR", "The pagination cursor is not valid", 422) from None
        return InquiryList(items=[to_read(item) for item in rows], next_cursor=next_cursor)

    def update(self, inquiry_id: UUID, data: InquiryUpdate, expected_revision: int) -> InquiryRead:
        payload = data.model_dump(exclude_none=True)
        if not payload:
            return self.get(inquiry_id)

        # Lock the row and read the latest committed state. AI extraction
        # merges into extracted_fields under the same lock without bumping
        # revision, so an unlocked read here could write back a stale field map
        # and drop AI results committed in between.
        inquiry = self.repo.get_for_update(inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        # Optimistic concurrency: fail fast here; the mapper's version_id_col
        # (optimistic_revision) also puts `WHERE revision = ...` on the UPDATE.
        if inquiry.revision != expected_revision:
            raise AppError(
                "REVISION_CONFLICT",
                "Inquiry was modified by another request",
                409,
                {"expected_revision": expected_revision, "current_revision": inquiry.revision},
            )

        before: dict = {}
        after: dict = {}

        if "subject" in payload:
            before["subject"] = inquiry.subject
            inquiry.subject = payload["subject"]
            after["subject"] = inquiry.subject

        if "workflow_status" in payload:
            before["workflow_status"] = inquiry.workflow_status
            inquiry.workflow_status = payload["workflow_status"]
            after["workflow_status"] = inquiry.workflow_status

        if "extracted_fields" in payload:
            edits = data.extracted_fields or {}
            current = dict(inquiry.extracted_fields or {})
            field_before: dict = {}
            field_after: dict = {}
            for name, edit in edits.items():
                field_before[name] = current.get(name)
                # Human edits always claim ownership (A2): subsequent AI
                # re-runs must not overwrite them.
                current[name] = {
                    "value": edit.value,
                    "status": edit.status,
                    "origin": ORIGIN_HUMAN,
                    "evidence": edit.evidence,
                }
                field_after[name] = current[name]
            inquiry.extracted_fields = current
            before["extracted_fields"] = field_before
            after["extracted_fields"] = field_after

        inquiry.revision = expected_revision + 1
        self.session.flush()

        self.audit.record(
            action="INQUIRY_UPDATED",
            entity_type="inquiry",
            entity_id=inquiry.id,
            inquiry_id=inquiry.id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            before=before,
            after=after,
            request_id=self.request_id,
        )
        self.session.commit()
        return to_read(self._require(inquiry_id))

    def snapshot(self, inquiry_id: UUID) -> InquirySnapshot:
        """Server-side Level 1 aggregate (docs/API_DESIGN.md:28)."""
        inquiry = self._require(inquiry_id)
        stored = inquiry.extracted_fields or {}

        fields: list[SnapshotField] = []
        missing: list[str] = []
        human_edited: list[str] = []
        for name in EDITABLE_FIELDS:
            raw = stored.get(name)
            if not isinstance(raw, dict):
                fields.append(SnapshotField(name=name))
                missing.append(name)
                continue
            field = SnapshotField(
                name=name,
                value=raw.get("value"),
                status=raw.get("status") or "INSUFFICIENT_DATA",
                origin=raw.get("origin"),
                evidence=raw.get("evidence"),
            )
            fields.append(field)
            if field.value is None or field.status in _ABSENT_STATUSES:
                missing.append(name)
            if raw.get("origin") == ORIGIN_HUMAN:
                human_edited.append(name)

        latest = self.session.scalar(
            select(InquiryExtractionRecord)
            .where(InquiryExtractionRecord.inquiry_id == inquiry_id)
            .order_by(InquiryExtractionRecord.created_at.desc(), InquiryExtractionRecord.id.desc())
            .limit(1)
        )
        extraction_count = self.session.scalar(
            select(func.count()).select_from(InquiryExtractionRecord).where(
                InquiryExtractionRecord.inquiry_id == inquiry_id
            )
        ) or 0
        file_count = self.session.scalar(
            select(func.count()).select_from(InquiryFile).where(InquiryFile.inquiry_id == inquiry_id)
        ) or 0
        failed_file_count = self.session.scalar(
            select(func.count()).select_from(InquiryFile).where(
                InquiryFile.inquiry_id == inquiry_id, InquiryFile.parse_status == "FAILED"
            )
        ) or 0
        evidence_count = self.session.scalar(
            select(func.count()).select_from(Evidence).where(Evidence.inquiry_id == inquiry_id)
        ) or 0

        return InquirySnapshot(
            inquiry_id=inquiry.id,
            subject=inquiry.subject,
            customer_name=inquiry.customer.legal_name if inquiry.customer else None,
            source_type=inquiry.source_type,
            workflow_status=inquiry.workflow_status,
            revision=inquiry.revision,
            fields=fields,
            missing_fields=missing,
            human_edited_fields=human_edited,
            latest_extraction_id=latest.id if latest else None,
            latest_extraction_status=latest.status if latest else None,
            latest_extraction_at=latest.created_at if latest else None,
            extraction_count=extraction_count,
            file_count=file_count,
            failed_file_count=failed_file_count,
            evidence_count=evidence_count,
            created_at=inquiry.created_at,
            updated_at=inquiry.updated_at,
        )

    def _require(self, inquiry_id: UUID) -> Inquiry:
        inquiry = self.repo.get(inquiry_id)
        if not inquiry:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        return inquiry
