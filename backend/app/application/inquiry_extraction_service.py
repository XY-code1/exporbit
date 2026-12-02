import hashlib
import time
from uuid import UUID

from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.audit import AI_ACTOR, AuditRecorder
from app.domains.extraction.models import InquiryExtractionRecord
from app.domains.extraction.projection import apply_extraction_to_fields
from app.domains.extraction.repository import InquiryExtractionRepository
from app.domains.extraction.v2_prompt import EXTRACTION_V2_PROMPT
from app.domains.extraction.v2_schemas import ExtractionResponse, StructuredInquiryExtraction
from app.domains.inquiry.repository import InquiryRepository
from app.domains.llm_run.models import LLMRun
from app.domains.llm_run.repository import LLMRunRepository
from app.infrastructure.database import run_db
from app.providers.contracts import LLMProvider, Message, MessageRole, ProviderError


class InquiryExtractionService:
    def __init__(self, session: Session, provider: LLMProvider | None = None, request_id: str | None = None):
        self.session = session
        self.provider = provider
        self.request_id = request_id
        self.audit = AuditRecorder(session)
        self.inquiries = InquiryRepository(session)
        self.extractions = InquiryExtractionRepository(session)
        self.runs = LLMRunRepository(session)

    @staticmethod
    def _serialize(record: InquiryExtractionRecord) -> ExtractionResponse:
        return ExtractionResponse(
            extraction_id=str(record.id),
            inquiry_id=str(record.inquiry_id),
            structured_data=(
                StructuredInquiryExtraction.model_validate(record.structured_data)
                if record.structured_data is not None
                else None
            ),
            extraction_status=record.status,
            provider=record.provider_code,
            model=record.model,
            error_code=record.error_code,
            created_at=record.created_at.isoformat(),
        )

    def get_latest(self, inquiry_id: UUID) -> ExtractionResponse | None:
        inquiry = self.inquiries.get(inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        record = self.extractions.get_latest(inquiry_id)
        return self._serialize(record) if record is not None else None

    def list_history(self, inquiry_id: UUID) -> list[ExtractionResponse]:
        inquiry = self.inquiries.get(inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        return [self._serialize(record) for record in self.extractions.list_for_inquiry(inquiry_id)]

    def get_record(self, inquiry_id: UUID, extraction_id: UUID) -> ExtractionResponse:
        inquiry = self.inquiries.get(inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        record = self.extractions.get(inquiry_id, extraction_id)
        if record is None:
            raise AppError(
                "EXTRACTION_NOT_FOUND",
                "Extraction record not found",
                404,
                {"inquiry_id": str(inquiry_id), "extraction_id": str(extraction_id)},
            )
        return self._serialize(record)

    async def extract(self, inquiry_id: UUID) -> ExtractionResponse:
        # Three phases: DB reads in a worker thread (transaction closed), the
        # LLM call on the event loop, DB writes in a worker thread. No SQL runs
        # on the loop and no connection is idle in transaction across the call.
        raw_text = await run_db(self._load_raw_text, inquiry_id)
        started = time.perf_counter()
        data = None
        error_code = None
        usage = None
        attempts = 1
        model = getattr(self.provider, "model_name", "deepseek-chat")
        try:
            result = await self.provider.generate_structured(
                purpose="inquiry_extraction_v2",
                messages=[
                    Message(role=MessageRole.SYSTEM, content=EXTRACTION_V2_PROMPT),
                    Message(role=MessageRole.USER, content=raw_text),
                ],
                output_schema=StructuredInquiryExtraction,
                model=model,
                temperature=0.0,
                max_tokens=3000,
            )
            data = result.data
            usage = result.usage
            attempts = result.attempts
            model = result.model
        except ProviderError as exc:
            error_code = exc.code.value
            attempts = int(exc.details.get("attempts") or 1)
        latency_ms = int((time.perf_counter() - started) * 1000)
        return await run_db(
            self._persist,
            inquiry_id,
            raw_text=raw_text,
            data=data,
            error_code=error_code,
            usage=usage,
            attempts=attempts,
            model=model,
            latency_ms=latency_ms,
        )

    def _load_raw_text(self, inquiry_id: UUID) -> str:
        inquiry = self.inquiries.get(inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        if self.provider is None:
            raise AppError("PROVIDER_UNAVAILABLE", "Extraction provider is unavailable", 503)
        raw_text = inquiry.raw_text
        # End the read transaction before the (slow) LLM call. Nothing has been
        # written; expire_on_commit=False keeps attributes readable.
        self.session.commit()
        return raw_text

    def _persist(
        self,
        inquiry_id: UUID,
        *,
        raw_text: str,
        data: StructuredInquiryExtraction | None,
        error_code: str | None,
        usage,
        attempts: int,
        model: str,
        latency_ms: int,
    ) -> ExtractionResponse:
        run = self.runs.add(LLMRun(
            purpose="inquiry_extraction_v2", provider_code="deepseek", model=model,
            status="SUCCESS" if data else "PROVIDER_ERROR", error_code=error_code,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            total_tokens=usage.total_tokens if usage else 0,
            latency_ms=latency_ms,
            input_hash=hashlib.sha256(raw_text.encode()).hexdigest(),
            inquiry_id=inquiry_id, repair_used=False, attempts=attempts,
        ))
        record = self.extractions.add(InquiryExtractionRecord(
            inquiry_id=inquiry_id, llm_run_id=run.id,
            structured_data=data.model_dump(mode="json") if data else None,
            status="SUCCESS" if data else "FAILED", provider_code="deepseek",
            model=model, error_code=error_code,
        ))
        if data is not None:
            # Re-read the inquiry under a row lock. A human may have edited
            # fields while the LLM was running; merging into the stale copy
            # read before the call would silently overwrite those HUMAN edits.
            inquiry = self.inquiries.get_for_update(inquiry_id)
            if inquiry is None:
                self.session.rollback()
                raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
            # 成功抽取才更新询盘的字段视图；失败时保留既有事实与人工编辑
            # （docs/PROVIDER_DESIGN.md:31）。人工拥有的字段不被覆盖，
            # 原文与 revision 不受抽取影响。
            merged, changed = apply_extraction_to_fields(inquiry.extracted_fields, data)
            if changed:
                before_fields = dict(inquiry.extracted_fields or {})
                inquiry.extracted_fields = merged
                # JSONB 属性被整体替换时需显式标记，避免 ORM 漏掉脏检查。
                flag_modified(inquiry, "extracted_fields")
                # revision intentionally stays put: it versions human edits
                # only. Human updates take the same row lock (see
                # InquiryService.update), so the two writers serialize and each
                # merges onto the other's committed field map.
                # 审计归 AI：与人工修改区分开，便于回答"谁改的"。
                self.audit.record(
                    action="EXTRACTION_APPLIED",
                    entity_type="inquiry",
                    entity_id=inquiry.id,
                    inquiry_id=inquiry.id,
                    actor_id=AI_ACTOR,
                    actor_type="AI",
                    before={"extracted_fields": before_fields},
                    after={"extracted_fields": merged, "extraction_id": str(record.id)},
                    request_id=self.request_id,
                )
        self.session.commit()
        self.session.refresh(record)
        return self._serialize(record)
