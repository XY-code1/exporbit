"""Knowledge research orchestration.

Design points that matter:

1. **Single-source failure isolation.** A provider raising
   `KnowledgeProviderError` is recorded as UNAVAILABLE for that provider only.
   The run continues, keeps the results that worked, and ends as
   PARTIAL_SUCCESS. Inquiry handling never fails because a knowledge source is
   down (docs/PROVIDER_DESIGN.md section 6).

2. **Candidates, not evidence.** Provider output is persisted as a
   `DiscoveryCandidate`. Only `decide_candidate(ACCEPTED)` promotes it into
   `evidence` (docs/PROVIDER_DESIGN.md section 5). The previous prototype wrote
   provider output straight into evidence, skipping that gate.

3. **DEMO stays DEMO.** `provider_mode` and `is_demo` are copied from the
   registered provider and checked against the adapter, so demo content cannot
   be relabelled as live on the way through.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.audit import AI_ACTOR, LOCAL_ACTOR, AuditRecorder
from app.domains.evidence.models import Evidence, SourceProvider
from app.domains.evidence.service import EvidenceService, content_hash
from app.domains.inquiry.models import Inquiry
from app.infrastructure.database import run_db
from app.domains.research.models import BusinessQuestion, DiscoveryCandidate, ResearchRun
from app.domains.research.schemas import (
    BusinessQuestionCreate,
    BusinessQuestionRead,
    BusinessQuestionUpdate,
    CandidateDecision,
    DiscoveryCandidateRead,
    ProviderOutcome,
    ResearchRunRead,
    ResearchRunRequest,
)
from app.providers.knowledge import DemoZhihuProvider
from app.providers.knowledge.zhihu import (
    ZhihuDirectAnswerProvider,
    ZhihuGlobalSearchProvider,
    ZhihuSearchProvider,
)
from app.providers.knowledge.contracts import (
    KnowledgeProvider,
    KnowledgeProviderError,
    ProviderMode,
    SourceDocument,
)

@dataclass(frozen=True)
class _ResearchTarget:
    """A provider resolved in phase 1, detached from the session."""

    provider_id: UUID
    code: str
    mode: str
    factory: type | None


@dataclass(frozen=True)
class _ResearchPlan:
    inquiry_id: UUID
    question_id: UUID | None
    query: str
    targets: list[_ResearchTarget]
    started_at: datetime


# Only adapters that actually exist may run. `zhihu_live` and `global_search`
# are real adapters backed by the official Zhihu open platform (see
# docs/ZHIHU_LIVE_DECISION_S3.md). `fixture_live` is synthetic POC data and is
# deliberately absent: it is not a real external integration.
RESEARCH_PROVIDERS: dict[str, type] = {
    "zhihu_demo": DemoZhihuProvider,
    "zhihu_live": ZhihuSearchProvider,
    "global_search": ZhihuGlobalSearchProvider,
    "zhihu_direct_answer": ZhihuDirectAnswerProvider,
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ResearchService:
    def __init__(self, session: Session, request_id: str | None = None):
        self.session = session
        self.audit = AuditRecorder(session)
        self.evidence = EvidenceService(session)
        self.request_id = request_id

    # -- business questions ------------------------------------------------

    def list_questions(self, inquiry_id: UUID) -> list[BusinessQuestionRead]:
        self._require_inquiry(inquiry_id)
        rows = self.session.scalars(
            select(BusinessQuestion)
            .where(BusinessQuestion.inquiry_id == inquiry_id)
            .order_by(BusinessQuestion.sort_order, BusinessQuestion.created_at)
        ).all()
        return [BusinessQuestionRead.model_validate(row) for row in rows]

    def add_question(self, inquiry_id: UUID, payload: BusinessQuestionCreate) -> BusinessQuestionRead:
        self._require_inquiry(inquiry_id)
        highest = self.session.scalar(
            select(BusinessQuestion.sort_order)
            .where(BusinessQuestion.inquiry_id == inquiry_id)
            .order_by(BusinessQuestion.sort_order.desc())
            .limit(1)
        )
        question = BusinessQuestion(
            inquiry_id=inquiry_id,
            text=payload.text,
            origin=payload.origin,
            status="OPEN",
            sort_order=(highest or 0) + 1,
        )
        self.session.add(question)
        self.session.flush()
        self.audit.record(
            action="BUSINESS_QUESTION_ADDED",
            entity_type="business_question",
            entity_id=question.id,
            inquiry_id=inquiry_id,
            actor_id=LOCAL_ACTOR if payload.origin == "HUMAN" else AI_ACTOR,
            actor_type=payload.origin,
            after={"text": question.text, "origin": question.origin},
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(question)
        return BusinessQuestionRead.model_validate(question)

    def update_question(
        self, inquiry_id: UUID, question_id: UUID, payload: BusinessQuestionUpdate, expected_revision: int
    ) -> BusinessQuestionRead:
        self._require_inquiry(inquiry_id)
        question = self.session.get(BusinessQuestion, question_id)
        if question is None or question.inquiry_id != inquiry_id:
            raise AppError("QUESTION_NOT_FOUND", "Business question not found", 404, {"question_id": str(question_id)})
        if question.revision != expected_revision:
            raise AppError(
                "REVISION_CONFLICT",
                "Business question was modified by another request",
                409,
                {"expected_revision": expected_revision, "current_revision": question.revision},
            )
        before = {"text": question.text, "status": question.status, "sort_order": question.sort_order}
        if payload.text is not None:
            question.text = payload.text.strip()
        if payload.status is not None:
            question.status = payload.status
        if payload.sort_order is not None:
            question.sort_order = payload.sort_order
        question.revision = expected_revision + 1
        self.session.flush()
        self.audit.record(
            action="BUSINESS_QUESTION_UPDATED",
            entity_type="business_question",
            entity_id=question.id,
            inquiry_id=inquiry_id,
            before=before,
            after={"text": question.text, "status": question.status, "sort_order": question.sort_order},
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(question)
        return BusinessQuestionRead.model_validate(question)

    def delete_question(self, inquiry_id: UUID, question_id: UUID) -> None:
        self._require_inquiry(inquiry_id)
        question = self.session.get(BusinessQuestion, question_id)
        if question is None or question.inquiry_id != inquiry_id:
            raise AppError("QUESTION_NOT_FOUND", "Business question not found", 404, {"question_id": str(question_id)})
        self.session.delete(question)
        self.session.commit()

    # -- research runs -----------------------------------------------------

    async def run_research(self, inquiry_id: UUID, payload: ResearchRunRequest) -> ResearchRunRead:
        # Three phases so no SQL runs on the event loop and no connection sits
        # idle in transaction while providers are fetched (seconds to minutes
        # for live sources with retries):
        #   1. validate + resolve providers (worker thread, transaction closed)
        #   2. fetch from executable providers concurrently (event loop)
        #   3. persist run, candidates and health in one transaction (worker)
        plan = await run_db(self._plan_research, inquiry_id, payload)
        fetched = await asyncio.gather(*(self._fetch(target, plan.query) for target in plan.targets))
        return await run_db(self._persist_research, plan, fetched)

    def _plan_research(self, inquiry_id: UUID, payload: ResearchRunRequest) -> _ResearchPlan:
        self._require_inquiry(inquiry_id)

        question = None
        if payload.question_id is not None:
            question = self.session.get(BusinessQuestion, payload.question_id)
            if question is None or question.inquiry_id != inquiry_id:
                raise AppError("QUESTION_NOT_FOUND", "Business question not found", 404)
        query = (payload.query or (question.text if question else "")).strip()
        if not query:
            raise AppError("QUERY_REQUIRED", "A research query is required", 422)

        targets = [
            _ResearchTarget(provider_id=row.id, code=row.code, mode=row.mode, factory=factory)
            for row, factory in self._resolve_providers(payload.provider_codes)
        ]
        plan = _ResearchPlan(
            inquiry_id=inquiry_id,
            question_id=question.id if question else None,
            query=query,
            targets=targets,
            started_at=_now(),
        )
        # _resolve_providers may seed the provider registry; persist that and
        # close the transaction before any provider is called.
        self.session.commit()
        return plan

    @staticmethod
    async def _fetch(target: _ResearchTarget, query: str) -> list[SourceDocument] | KnowledgeProviderError | None:
        """Fetch one provider. Isolated failures are returned, not raised.

        Adapters that support `fetch_many` return their top results (real
        sources return several); older adapters fall back to a single document.
        """
        if target.factory is None:
            return None
        adapter: KnowledgeProvider = target.factory()
        try:
            fetch_many = getattr(adapter, "fetch_many", None)
            if callable(fetch_many):
                return list(await fetch_many(query))
            return [await adapter.fetch(query)]
        except KnowledgeProviderError as exc:
            return exc

    def _persist_research(
        self, plan: _ResearchPlan, fetched: list[SourceDocument | KnowledgeProviderError | None]
    ) -> ResearchRunRead:
        run = ResearchRun(
            inquiry_id=plan.inquiry_id,
            question_id=plan.question_id,
            query=plan.query,
            status="RUNNING",
            provider_count=len(plan.targets),
            provider_results=[],
            started_at=plan.started_at,
        )
        self.session.add(run)
        self.session.flush()

        outcomes: list[ProviderOutcome] = []
        candidates: list[DiscoveryCandidate] = []

        for target, result in zip(plan.targets, fetched, strict=True):
            row = self.session.get(SourceProvider, target.provider_id)
            is_demo = target.mode == ProviderMode.DEMO.value
            if result is None:
                # Registered but not executable (e.g. PLANNED). Recorded, not run.
                outcomes.append(
                    ProviderOutcome(
                        provider_code=target.code,
                        provider_mode=target.mode,
                        status="SKIPPED",
                        error_code="PROVIDER_NOT_AVAILABLE",
                        is_demo=is_demo,
                    )
                )
                continue
            if isinstance(result, KnowledgeProviderError):
                # Isolated failure: this provider only.
                if row is not None:
                    row.last_health_status = "UNAVAILABLE"
                outcomes.append(
                    ProviderOutcome(
                        provider_code=target.code,
                        provider_mode=target.mode,
                        status="UNAVAILABLE",
                        error_code=result.code.value,
                        is_demo=is_demo,
                    )
                )
                continue

            documents = result
            for document in documents:
                if document.provider_mode.value != target.mode or document.is_demo is not is_demo:
                    raise AppError(
                        "PROVIDER_MISMATCH",
                        "Provider document metadata does not match the registered mode",
                        500,
                        {"code": target.code, "registered_mode": target.mode},
                    )

            usable = [document for document in documents if document.content.strip()]
            if not usable:
                outcomes.append(
                    ProviderOutcome(
                        provider_code=target.code,
                        provider_mode=target.mode,
                        status="UNAVAILABLE",
                        error_code="PROVIDER_EMPTY_RESULT",
                        is_demo=is_demo,
                    )
                )
                continue

            for document in usable:
                text = document.content.strip()
                candidate = DiscoveryCandidate(
                    inquiry_id=plan.inquiry_id,
                    run_id=run.id,
                    provider_id=target.provider_id,
                    provider_code=target.code,
                    provider_mode=target.mode,
                    source_category=document.source_category.value,
                    is_demo=is_demo,
                    title=document.title.strip()[:300],
                    canonical_url=document.canonical_url,
                    captured_text=text,
                    content_hash=content_hash(text),
                    source_published_at=document.published_at,
                    usage_note=document.usage_note,
                    meta=document.meta or {},
                    state="PENDING",
                )
                self.session.add(candidate)
                candidates.append(candidate)
            if row is not None:
                row.last_health_status = "AVAILABLE"
            outcomes.append(
                ProviderOutcome(
                    provider_code=target.code,
                    provider_mode=target.mode,
                    status="SUCCEEDED",
                    candidate_count=len(usable),
                    is_demo=is_demo,
                )
            )

        succeeded = sum(1 for item in outcomes if item.status == "SUCCEEDED")
        failed = len(outcomes) - succeeded
        if succeeded and failed:
            run.status = "PARTIAL_SUCCESS"
        elif succeeded:
            run.status = "SUCCESS"
        else:
            run.status = "FAILED"
        run.succeeded_count = succeeded
        run.failed_count = failed
        run.provider_results = [item.model_dump(mode="json") for item in outcomes]
        run.finished_at = _now()

        if plan.question_id is not None and succeeded:
            # Re-read under a row lock: the question may have been edited (or
            # deleted) while providers were running. Mutating the copy from
            # phase 1 would raise StaleDataError and discard the whole run.
            question = self.session.scalar(
                select(BusinessQuestion)
                .where(BusinessQuestion.id == plan.question_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if question is not None:
                question.status = "RESEARCHING"
            else:
                run.question_id = None

        self.session.flush()
        self.audit.record(
            action="RESEARCH_RUN_EXECUTED",
            entity_type="research_run",
            entity_id=run.id,
            inquiry_id=plan.inquiry_id,
            actor_id=AI_ACTOR,
            actor_type="AI",
            after={
                "query": plan.query,
                "status": run.status,
                "succeeded": succeeded,
                "failed": failed,
                "provider_results": run.provider_results,
            },
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(run)
        return self._to_run_read(run)

    def list_runs(self, inquiry_id: UUID, limit: int = 50) -> list[ResearchRunRead]:
        self._require_inquiry(inquiry_id)
        rows = self.session.scalars(
            select(ResearchRun)
            .where(ResearchRun.inquiry_id == inquiry_id)
            .order_by(ResearchRun.created_at.desc(), ResearchRun.id.desc())
            .limit(limit)
        ).all()
        return [self._to_run_read(row) for row in rows]

    # -- candidates --------------------------------------------------------

    def list_candidates(self, inquiry_id: UUID, state: str | None = None) -> list[DiscoveryCandidateRead]:
        self._require_inquiry(inquiry_id)
        stmt = select(DiscoveryCandidate).where(DiscoveryCandidate.inquiry_id == inquiry_id)
        if state:
            stmt = stmt.where(DiscoveryCandidate.state == state)
        rows = self.session.scalars(
            stmt.order_by(DiscoveryCandidate.created_at.desc(), DiscoveryCandidate.id.desc())
        ).all()
        return [DiscoveryCandidateRead.model_validate(row) for row in rows]

    def decide_candidate(
        self, inquiry_id: UUID, candidate_id: UUID, payload: CandidateDecision
    ) -> DiscoveryCandidateRead:
        """Promote a candidate into evidence, or reject it.

        Promotion reuses the stored snapshot and hash, so accepted evidence is
        byte-identical to what the provider returned.
        """
        self._require_inquiry(inquiry_id)
        candidate = self.session.get(DiscoveryCandidate, candidate_id)
        if candidate is None or candidate.inquiry_id != inquiry_id:
            raise AppError(
                "CANDIDATE_NOT_FOUND", "Discovery candidate not found", 404, {"candidate_id": str(candidate_id)}
            )
        if candidate.state != "PENDING":
            raise AppError(
                "CANDIDATE_ALREADY_DECIDED",
                "This candidate was already accepted or rejected",
                409,
                {"state": candidate.state, "evidence_id": str(candidate.evidence_id) if candidate.evidence_id else None},
            )

        actor = payload.decided_by or LOCAL_ACTOR
        candidate.state = payload.state
        candidate.decided_by = actor
        candidate.decided_at = _now()

        if payload.state == "ACCEPTED":
            evidence = Evidence(
                inquiry_id=inquiry_id,
                provider_id=candidate.provider_id,
                source_category=candidate.source_category,
                provider_mode=candidate.provider_mode,
                is_demo=candidate.is_demo,
                title=candidate.title,
                canonical_url=candidate.canonical_url,
                captured_text=candidate.captured_text,
                content_hash=candidate.content_hash,
                source_published_at=candidate.source_published_at,
                captured_at=_now(),
                availability_status="AVAILABLE",
                credibility_status=payload.credibility_status,
                captured_by=actor,
                usage_note=candidate.usage_note,
            )
            self.session.add(evidence)
            self.session.flush()
            candidate.evidence_id = evidence.id

        self.session.flush()
        self.audit.record(
            action="DISCOVERY_CANDIDATE_DECIDED",
            entity_type="discovery_candidate",
            entity_id=candidate.id,
            inquiry_id=inquiry_id,
            actor_id=actor,
            actor_type="HUMAN",
            before={"state": "PENDING"},
            after={
                "state": candidate.state,
                "evidence_id": str(candidate.evidence_id) if candidate.evidence_id else None,
                "provider_code": candidate.provider_code,
                "is_demo": candidate.is_demo,
            },
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(candidate)
        return DiscoveryCandidateRead.model_validate(candidate)

    # -- helpers -----------------------------------------------------------

    def _resolve_providers(self, codes: list[str] | None) -> list[tuple[SourceProvider, type | None]]:
        self.evidence.seed_providers()
        rows = {row.code: row for row in self.session.scalars(select(SourceProvider))}

        if codes:
            missing = [code for code in codes if code not in rows]
            if missing:
                raise AppError("PROVIDER_NOT_FOUND", "Provider is not registered", 404, {"codes": missing})
            selected = [rows[code] for code in codes]
        else:
            # Default: every enabled provider that has an executable adapter.
            selected = [
                row for row in rows.values()
                if row.enabled and row.code in RESEARCH_PROVIDERS
            ]
            if not selected:
                raise AppError("NO_PROVIDER_AVAILABLE", "No executable knowledge provider is enabled", 409)

        resolved: list[tuple[SourceProvider, type | None]] = []
        for row in sorted(selected, key=lambda item: item.code):
            factory = RESEARCH_PROVIDERS.get(row.code)
            if not row.enabled or row.mode == ProviderMode.PLANNED.value:
                factory = None
            resolved.append((row, factory))
        return resolved

    def _to_run_read(self, run: ResearchRun) -> ResearchRunRead:
        candidates = self.session.scalars(
            select(DiscoveryCandidate)
            .where(DiscoveryCandidate.run_id == run.id)
            .order_by(DiscoveryCandidate.created_at, DiscoveryCandidate.id)
        ).all()
        return ResearchRunRead(
            id=run.id,
            inquiry_id=run.inquiry_id,
            question_id=run.question_id,
            query=run.query,
            status=run.status,
            provider_count=run.provider_count,
            succeeded_count=run.succeeded_count,
            failed_count=run.failed_count,
            provider_results=[ProviderOutcome(**item) for item in (run.provider_results or [])],
            started_at=run.started_at,
            finished_at=run.finished_at,
            candidates=[DiscoveryCandidateRead.model_validate(row) for row in candidates],
        )

    def _require_inquiry(self, inquiry_id: UUID) -> Inquiry:
        inquiry = self.session.get(Inquiry, inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        return inquiry
