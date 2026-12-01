"""预置一条完整的演示数据（仅用于演示/评审）。

故事线：一封德国买家询盘 → AI 结构化提取 → 真实知乎证据（手工导入）→ 洞察 →
建议行动。评审打开页面就能点完整流程，不用现场建数据。

幂等：以固定主题判断是否已存在，重复执行不会重复创建。
可通过 `SEED_DEMO_DATA=true` 在启动时执行，或用
`python -m scripts.seed_demo` 手动执行。
"""
from __future__ import annotations

import hashlib
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.application.action_service import ActionService
from app.domains.action.schemas import BusinessActionCreate
from app.domains.evidence.service import EvidenceService
from app.domains.extraction.models import InquiryExtractionRecord
from app.domains.inquiry.models import Inquiry

log = logging.getLogger(__name__)

DEMO_SUBJECT = "【演示】Nordlicht GmbH 需要 1,000 副 ANC 耳机（德国）"

_RAW_TEXT = (
    "Hello, we are Nordlicht GmbH (Berlin). We need 1,000 pairs of ANC wireless earbuds "
    "for the German retail market, with our logo printed on the case. Please confirm "
    "CE certification coverage and the earliest delivery date. Target price is 12 EUR/unit."
)

_STRUCTURED = {
    "customer": {
        "customer_name": {"value": "Kaufhaus Buyer", "status": "CONFIRMED"},
        "company_name": {"value": "Nordlicht GmbH", "status": "CONFIRMED"},
        "email": {"value": "procurement@nordlicht.example", "status": "CONFIRMED"},
        "country": {"value": "DE", "status": "CONFIRMED"},
    },
    "products": [
        {
            "product_type": {"value": "ANC 无线耳机", "status": "CONFIRMED"},
            "product_description": {"value": "入耳式 ANC 耳机，印客户 Logo", "status": "CONFIRMED"},
            "quantity": {"value": 1000, "status": "CONFIRMED"},
            "quantity_unit": {"value": "副", "status": "CONFIRMED"},
            "specifications": {"value": {"降噪": "ANC", "蓝牙": "5.3", "续航": "≥6 小时"}, "status": "CONFIRMED"},
            "customization_requirements": {"value": ["Logo 印刷"], "status": "CONFIRMED"},
            "certification_requirements": {"value": ["CE", "RoHS"], "status": "CONFIRMED"},
        }
    ],
    "business": {
        "target_market": {"value": "德国", "status": "CONFIRMED"},
        "expected_delivery": {"value": None, "status": "NEEDS_CONFIRMATION"},
        "target_price": {"value": "12 EUR/unit", "status": "CONFIRMED"},
        "purchasing_intent": {"value": "零售渠道采购", "status": "CONFIRMED"},
    },
    "missing_fields": ["expected_delivery"],
    "clarification_questions": ["最早交期是什么时候？"],
}


def seed_demo_data(session_factory: sessionmaker) -> bool:
    """创建演示数据；已存在则返回 False。"""
    with session_factory() as session:
        if session.scalar(select(Inquiry.id).where(Inquiry.subject == DEMO_SUBJECT)):
            return False

        inquiry = Inquiry(
            subject=DEMO_SUBJECT,
            raw_text=_RAW_TEXT,
            source_type="TEXT",
            content_hash=hashlib.sha256(_RAW_TEXT.encode("utf-8")).hexdigest(),
        )
        session.add(inquiry)
        session.flush()

        session.add(
            InquiryExtractionRecord(
                inquiry_id=inquiry.id,
                status="SUCCESS",
                provider_code="deepseek",
                model="deepseek-chat",
                structured_data=_STRUCTURED,
            )
        )

        evidence = EvidenceService(session).capture_manual(
            inquiry.id,
            title="知乎：蓝牙耳机出口德国的认证与买家关注点（合成示例，演示用）",
            content=(
                "社区讨论摘要（演示数据，非实时）：德国买家通常关注 CE 符合性声明、包装回收标识、"
                "德语说明书与交期；部分渠道会要求 RoHS 与电池合规文件。价格敏感度中等，"
                "更看重认证齐备与交付稳定。以上为社区经验，不代表法规，需以官方文件为准。"
            ),
            source_category="ZHIHU",
            captured_by="demo-seed",
            usage_note="演示用固定内容，非实时搜索结果。",
        )

        insight = EvidenceService(session).create_insight(
            inquiry.id,
            statement=(
                "买家明确要求 CE/RoHS 覆盖与交期，且目标价 12 EUR/副偏低；"
                "报价前需先确认认证型号覆盖与最早交期，避免承诺无法满足的交期。"
            ),
            evidence_links=[(evidence.id, "SUPPORTS")],
            status="INFERRED",
            origin="AI",
        )

        ActionService(session).create(
            inquiry.id,
            BusinessActionCreate(
                insight_id=insight.id,
                title="向客户确认 CE 型号覆盖与最早交期",
                rationale="买家已明确要求认证与交期，目标价偏低，需先确认可承诺的交期。",
                priority="HIGH",
                action_object="CUSTOMER_INQUIRY",
                origin="AI",
            ),
        )

        session.commit()
        log.info("demo data seeded: inquiry=%s", inquiry.id)
        return True


def run(session_factory: sessionmaker) -> None:
    seeded = seed_demo_data(session_factory)
    print("demo data already present" if not seeded else "demo data seeded")
