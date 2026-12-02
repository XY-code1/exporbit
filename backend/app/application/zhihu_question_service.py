"""知乎求助草稿：把询盘里的共性疑难点脱敏成一条社区提问。

定位：当某封询盘出现 `INSUFFICIENT_DATA` / `NEEDS_CONFIRMATION` 的合规或买家
疑难、而现成资料不足时，帮业务员生成一条**脱敏**的知乎提问草稿，向社区同行
求助。它是「经验沉淀」的入口，不替代证据链。

硬性脱敏：提示词明确要求不得出现客户公司名、联系人、邮箱、数量、价格、
订单与任何可识别商业信息；只保留产品品类、目标国家与问题本身。
"""
from __future__ import annotations

import json
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.extraction.repository import InquiryExtractionRepository
from app.domains.inquiry.models import Inquiry
from app.providers.contracts import LLMProvider, Message, MessageRole, ProviderError
from app.providers.knowledge.contracts import SourceCategory

_SYSTEM = """你是外贸社区的内容策划。根据业务员提供的询盘疑难点，生成一条适合发布到知乎的提问草稿。

硬性规则：
1. 必须脱敏：不得出现客户公司名、联系人、邮箱、电话、订单数量、价格、交期承诺等任何可识别商业信息。
2. 只保留产品品类、目标国家/市场、以及需要同行经验的合规或买家疑难。
3. 标题要具体、可被同行搜索到；正文说明背景、已经了解到的信息、以及具体想问的问题。
4. 不编造数据，不把它写成营销内容。
5. 只输出 JSON：{"title": string, "body": string, "topics": string[]}。topics 为 3-5 个中文话题词。"""

_USER = """询盘主题：{subject}
目标市场：{market}
产品品类：{category}
信息缺口与待确认项：
{gaps}

已掌握的公开资料（供你判断，不要照抄）：
{evidence}

请生成一条脱敏的知乎提问草稿。"""


class ZhihuQuestionService:
    def __init__(self, session: Session):
        self.session = session

    async def draft(self, inquiry_id: UUID, provider: LLMProvider) -> dict:
        inquiry = self.session.get(Inquiry, inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})

        record = InquiryExtractionRepository(self.session).get_latest(inquiry_id)
        data = record.structured_data if record is not None and record.status == "SUCCESS" else None

        gaps: list[str] = []
        market = "未提及"
        category = "未提及"
        if data:
            business = data.get("business") or {}
            market = _value(business.get("target_market")) or market
            for requirement in data.get("products") or []:
                category = _value(requirement.get("product_type")) or category
                break
            for field in data.get("missing_fields") or []:
                gaps.append(f"缺失字段：{field}")
            for question in data.get("clarification_questions") or []:
                gaps.append(f"待确认：{question}")
            for section_name, section in (("客户", data.get("customer") or {}), ("业务", business)):
                for key, entry in section.items():
                    if isinstance(entry, dict) and entry.get("status") in {"INSUFFICIENT_DATA", "NEEDS_CONFIRMATION"}:
                        gaps.append(f"{section_name}.{key}：{entry.get('status')}")

        gaps = list(dict.fromkeys(gaps))
        if not gaps:
            raise AppError(
                "NO_GAP_TO_ASK",
                "这封询盘暂时没有需要向社区求助的信息缺口",
                400,
                {"inquiry_id": str(inquiry_id)},
            )

        evidence = self._evidence_summary(inquiry_id)
        try:
            result = await provider.generate_structured(
                purpose="zhihu_question_draft",
                messages=[
                    Message(role=MessageRole.SYSTEM, content=_SYSTEM),
                    Message(
                        role=MessageRole.USER,
                        content=_USER.format(
                            subject=inquiry.subject,
                            market=market,
                            category=category,
                            gaps="\n".join(f"- {item}" for item in gaps),
                            evidence=evidence or "暂无",
                        ),
                    ),
                ],
                output_schema=ZhihuQuestionDraft,
                model=getattr(provider, "model_name", None),
                temperature=0.2,
                max_tokens=1200,
            )
        except ProviderError as exc:
            raise AppError(
                "PROVIDER_UNAVAILABLE",
                "求助草稿生成失败",
                503,
                {"error_code": exc.code.value, "purpose": "zhihu_question_draft"},
            ) from None

        draft = result.data
        return {
            "title": draft.title,
            "body": draft.body,
            "topics": draft.topics,
            "gaps": gaps[:10],
            "provider": result.provider,
            "model": result.model,
            "usage_note": "草稿已脱敏，发布前请人工复核是否含有可识别客户信息。",
        }

    def _evidence_summary(self, inquiry_id: UUID) -> str:
        from sqlalchemy import select

        from app.domains.evidence.models import Evidence

        rows = self.session.scalars(
            select(Evidence).where(Evidence.inquiry_id == inquiry_id).order_by(Evidence.captured_at).limit(5)
        ).all()
        lines = []
        for row in rows:
            if row.source_category == SourceCategory.ZHIHU.value:
                continue  # 社区经验不重复引用
            lines.append(f"- [{row.source_category}] {row.title}: {row.captured_text[:160]}")
        return "\n".join(lines)


def _value(field: object) -> str | None:
    if isinstance(field, dict):
        value = field.get("value")
        return str(value) if value else None
    return None


from pydantic import BaseModel, Field  # noqa: E402


class ZhihuQuestionDraft(BaseModel):
    model_config = {"extra": "forbid"}
    title: str = Field(min_length=5, max_length=100)
    body: str = Field(min_length=20, max_length=2000)
    topics: list[str] = Field(min_length=3, max_length=5)
