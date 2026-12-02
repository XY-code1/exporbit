"""Communication studio application service.

Reply drafts are generated through the LLM provider from the inquiry's real
extraction plus user-selected evidence and insights. Versions are immutable;
every save or restore inserts a new version and bumps the communication
revision. Provider failures are returned as a normal, retryable error and never
create a fake version (docs/INQUIRY_WORKSPACE_ACCEPTANCE.md, H-05/H-08).
"""
from __future__ import annotations

import json
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.communication.models import Communication, CommunicationVersion
from app.domains.communication.schemas import (
    CommunicationCreate,
    CommunicationDraft,
    CommunicationDraftRead,
    CommunicationList,
    CommunicationRead,
    CommunicationVersionCreate,
    CommunicationVersionList,
    CommunicationVersionRead,
)
from app.domains.evidence.models import Evidence, Insight
from app.domains.extraction.repository import InquiryExtractionRepository
from app.domains.inquiry.models import Inquiry
from app.domains.product.models import InquiryProductMatch, Product
from app.infrastructure.database import run_db
from app.providers.contracts import LLMProvider, Message, MessageRole, ProviderError

_MAX_CONTEXT_CHARS = 12_000
_MAX_SNAPSHOT_CHARS = 1_200


def _require_inquiry(session: Session, inquiry_id: UUID) -> Inquiry:
    inquiry = session.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
    return inquiry


def _version_read(version: CommunicationVersion | None) -> CommunicationVersionRead | None:
    return CommunicationVersionRead.model_validate(version) if version is not None else None


def _communication_read(session: Session, communication: Communication) -> CommunicationRead:
    current = (
        session.get(CommunicationVersion, communication.current_version_id)
        if communication.current_version_id is not None
        else None
    )
    return CommunicationRead(
        id=communication.id,
        inquiry_id=communication.inquiry_id,
        purpose=communication.purpose,
        status=communication.status,
        current_version=_version_read(current),
        revision=communication.revision,
        created_at=communication.created_at,
        updated_at=communication.updated_at,
    )


def _build_context(
    session: Session,
    inquiry: Inquiry,
    evidence_ids: list[UUID],
    insight_ids: list[UUID],
) -> str:
    parts = [f"询盘主题：{inquiry.subject}", "", "询盘原文：", inquiry.raw_text]
    record = InquiryExtractionRepository(session).get_latest(inquiry.id)
    if record is not None and record.status == "SUCCESS" and record.structured_data:
        parts.extend(["", "结构化提取（含信息状态，null 表示信息不足）：", json.dumps(record.structured_data, ensure_ascii=False, indent=2)])
    # 企业产品档案：让回复基于真实可供应的型号、认证与交期，而不是泛泛而谈。
    matched = list(
        session.scalars(
            select(InquiryProductMatch)
            .where(InquiryProductMatch.inquiry_id == inquiry.id)
            .order_by(InquiryProductMatch.is_primary.desc(), InquiryProductMatch.created_at)
        )
    )
    if matched:
        parts.extend(["", "企业产品档案（匹配候选，供回复引用）："])
        for match in matched:
            product = session.get(Product, match.product_id)
            if product is None:
                continue
            capabilities = product.capabilities or {}
            specifications = "、".join(f"{key}: {value}" for key, value in (product.specifications or {}).items()) or "—"
            customization = "、".join(capabilities.get("customization") or []) or (
                "支持 OEM/ODM" if capabilities.get("oem_odm") else "—"
            )
            certifications = "、".join(capabilities.get("certifications") or []) or "—"
            delivery = capabilities.get("delivery") or "—"
            parts.append(
                f"- {product.sku} {product.name}（{'' if match.is_primary else '非'}主推，整体 {match.overall_status}）"
                f"｜规格：{specifications}"
                f"｜MOQ：{product.moq if product.moq is not None else '—'}"
                f"｜定制：{customization}"
                f"｜认证：{certifications}"
                f"｜交期：{delivery}"
            )

    evidence = list(session.scalars(select(Evidence).where(Evidence.id.in_(evidence_ids)))) if evidence_ids else []
    if evidence:
        parts.extend(["", "用户选定证据快照："])
        for item in evidence:
            snapshot = item.captured_text[:_MAX_SNAPSHOT_CHARS]
            parts.append(f"- [{item.source_category} / {item.provider_mode}{' / DEMO' if item.is_demo else ''}] {item.title}\n{snapshot}")
    insights = list(session.scalars(select(Insight).where(Insight.id.in_(insight_ids)))) if insight_ids else []
    if insights:
        parts.extend(["", "用户选定洞察："])
        for item in insights:
            parts.append(f"- [{item.status} / {item.origin}] {item.statement}")
    context = "\n".join(parts)
    return context[:_MAX_CONTEXT_CHARS]


_GENERATION_SYSTEM_PROMPT = """你是外贸商务回复助手。基于用户提供的真实询盘、结构化提取、证据与洞察，生成一封可直接编辑的商务回复草稿。

硬性规则：
1. 只使用已确认（CONFIRMED）或推断（INFERRED）且带值的信息；信息不足、待确认或不可用的内容不得写成事实。
2. 价格、交期、认证适用范围、OEM/ODM 能力、付款条件等未确认事项，必须用提问或“待确认”的方式表达，不得承诺。
3. 证据中的 DEMO 内容只能作为社区经验参考，不得表述为法规或官方事实。
4. 不自动发送邮件，不添加未在输入中出现的联系方式或公司承诺。
5. 输出必须是 JSON 对象，包含 subject、body、key_points、unconfirmed_items 四个字段。key_points 与 unconfirmed_items 为字符串数组。
6. body 使用用户指定的语言与语气，保持商务、简洁、可编辑。"""


class CommunicationService:
    def __init__(self, session: Session):
        self.session = session

    # -- targets ------------------------------------------------------------

    def list_for_inquiry(self, inquiry_id: UUID) -> CommunicationList:
        _require_inquiry(self.session, inquiry_id)
        rows = self.session.scalars(
            select(Communication).where(Communication.inquiry_id == inquiry_id).order_by(Communication.created_at.asc())
        )
        return CommunicationList(items=[_communication_read(self.session, row) for row in rows])

    def get_or_create(self, inquiry_id: UUID, payload: CommunicationCreate) -> CommunicationRead:
        _require_inquiry(self.session, inquiry_id)
        existing = self.session.scalar(select(Communication).where(Communication.inquiry_id == inquiry_id))
        if existing is not None:
            return _communication_read(self.session, existing)
        communication = Communication(inquiry_id=inquiry_id, purpose=payload.purpose)
        self.session.add(communication)
        self.session.commit()
        self.session.refresh(communication)
        return _communication_read(self.session, communication)

    def get(self, communication_id: UUID) -> CommunicationRead:
        communication = self.session.get(Communication, communication_id)
        if communication is None:
            raise AppError("COMMUNICATION_NOT_FOUND", "Communication not found", 404)
        return _communication_read(self.session, communication)

    # -- versions -----------------------------------------------------------

    def list_versions(self, communication_id: UUID) -> CommunicationVersionList:
        self.get(communication_id)
        rows = self.session.scalars(
            select(CommunicationVersion)
            .where(CommunicationVersion.communication_id == communication_id)
            .order_by(CommunicationVersion.version_number.desc())
        )
        return CommunicationVersionList(items=[CommunicationVersionRead.model_validate(row) for row in rows])

    def _next_version_number(self, communication_id: UUID) -> int:
        current = self.session.scalar(
            select(CommunicationVersion.version_number)
            .where(CommunicationVersion.communication_id == communication_id)
            .order_by(CommunicationVersion.version_number.desc())
            .limit(1)
        )
        return (current or 0) + 1

    def _insert_version(
        self,
        communication: Communication,
        payload: CommunicationVersionCreate | CommunicationDraft,
        *,
        origin: str,
        provider: str | None = None,
        model: str | None = None,
    ) -> CommunicationVersion:
        version = CommunicationVersion(
            communication_id=communication.id,
            version_number=self._next_version_number(communication.id),
            language=payload.language,
            tone=payload.tone,
            subject=payload.subject,
            body=payload.body,
            key_points=list(payload.key_points or []),
            unconfirmed_items=list(payload.unconfirmed_items or []),
            origin=origin,
            created_by=getattr(payload, "created_by", None),
            based_on_version_id=getattr(payload, "based_on_version_id", None),
        )
        self.session.add(version)
        self.session.flush()
        communication.current_version_id = version.id
        communication.status = "SAVED"
        communication.revision = communication.revision + 1
        self.session.commit()
        self.session.refresh(version)
        return version

    async def generate(
        self,
        communication_id: UUID,
        *,
        language: str,
        tone: str,
        evidence_ids: list[UUID],
        insight_ids: list[UUID],
        provider: LLMProvider,
    ) -> CommunicationDraftRead:
        # Generation persists nothing: build the context in a worker thread,
        # close the read transaction, then await the LLM with no DB resources
        # held and no SQL on the event loop.
        context = await run_db(self._load_generation_context, communication_id, evidence_ids, insight_ids)
        try:
            result = await provider.generate_structured(
                purpose="communication_draft",
                messages=[
                    Message(role=MessageRole.SYSTEM, content=_GENERATION_SYSTEM_PROMPT),
                    Message(
                        role=MessageRole.USER,
                        content=(
                            f"语言：{language}\n语气：{tone}\n\n"
                            f"{context}\n\n请只输出 JSON 对象。"
                        ),
                    ),
                ],
                output_schema=CommunicationDraft,
                model=getattr(provider, "model_name", None),
                temperature=0.0,
                max_tokens=2500,
            )
        except ProviderError as exc:
            raise AppError(
                "PROVIDER_UNAVAILABLE",
                "Reply generation provider is unavailable",
                503,
                {"error_code": exc.code.value, "purpose": "communication_draft"},
            ) from None
        draft = result.data
        return CommunicationDraftRead(
            subject=draft.subject,
            body=draft.body,
            key_points=draft.key_points,
            unconfirmed_items=draft.unconfirmed_items,
            provider=result.provider,
            model=result.model,
        )

    def _load_generation_context(
        self, communication_id: UUID, evidence_ids: list[UUID], insight_ids: list[UUID]
    ) -> str:
        communication = self.session.get(Communication, communication_id)
        if communication is None:
            raise AppError("COMMUNICATION_NOT_FOUND", "Communication not found", 404)
        inquiry = _require_inquiry(self.session, communication.inquiry_id)
        context = _build_context(self.session, inquiry, evidence_ids, insight_ids)
        self.session.commit()
        return context

    def save_version(self, communication_id: UUID, payload: CommunicationVersionCreate) -> CommunicationVersionRead:
        communication = self.session.get(Communication, communication_id)
        if communication is None:
            raise AppError("COMMUNICATION_NOT_FOUND", "Communication not found", 404)
        if payload.based_on_version_id is not None:
            based = self.session.get(CommunicationVersion, payload.based_on_version_id)
            if based is None or based.communication_id != communication_id:
                raise AppError(
                    "VERSION_NOT_FOUND",
                    "Based-on version does not belong to this communication",
                    404,
                    {"based_on_version_id": str(payload.based_on_version_id)},
                )
        version = self._insert_version(communication, payload, origin=payload.origin)
        return CommunicationVersionRead.model_validate(version)

    def restore_version(self, communication_id: UUID, version_id: UUID) -> CommunicationVersionRead:
        communication = self.session.get(Communication, communication_id)
        if communication is None:
            raise AppError("COMMUNICATION_NOT_FOUND", "Communication not found", 404)
        version = self.session.get(CommunicationVersion, version_id)
        if version is None or version.communication_id != communication_id:
            raise AppError("VERSION_NOT_FOUND", "Communication version not found", 404)
        # Restoring only loads the old version into the editor; the caller saves
        # it as a new version so history stays immutable.
        return CommunicationVersionRead.model_validate(version)

    def set_status(self, communication_id: UUID, status: str, expected_revision: int) -> CommunicationRead:
        communication = self.session.get(Communication, communication_id)
        if communication is None:
            raise AppError("COMMUNICATION_NOT_FOUND", "Communication not found", 404)
        if status not in {"DRAFT", "SAVED", "FINAL_CONFIRMED"}:
            raise AppError("COMMUNICATION_STATUS_INVALID", "Unsupported communication status", 400)
        stmt = (
            update(Communication)
            .where(Communication.id == communication_id, Communication.revision == expected_revision)
            .values(status=status, revision=expected_revision + 1)
            .returning(Communication.id)
        )
        if not self.session.scalar(stmt):
            self.session.rollback()
            raise AppError(
                "REVISION_CONFLICT",
                "Communication was modified by another request",
                409,
                {"expected_revision": expected_revision},
            )
        self.session.commit()
        return _communication_read(self.session, self.session.get(Communication, communication_id))
