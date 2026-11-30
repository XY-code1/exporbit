"""阶段 2：Customer Intelligence 数据模型与边界。

核心约束（docs/INQUIRY_WORKSPACE_SPEC.md E、docs/PRODUCT_DECISIONS_V1.0.md 第 10 条）：
- 不生成精确风险分数。
- "无结果"不等于"无风险"。
- 客户自述不得被当作已核实事实。
- 人工修正优先于 AI，且可追溯。
"""
import pytest

from app.api.dependencies import get_llm_provider
from app.domains.extraction.v2_schemas import StructuredInquiryExtraction
from app.providers.contracts import LLMResult, LLMUsage
from tests.conftest import requires_db
from tests.test_extraction_v2_schema import valid_payload

pytestmark = requires_db


class FakeProvider:
    model_name = "fake-deepseek"

    def __init__(self, payload=None):
        self.payload = payload or valid_payload()

    async def generate_structured(self, **kwargs):
        return LLMResult(
            data=StructuredInquiryExtraction.model_validate(self.payload),
            provider="deepseek", model=self.model_name,
            usage=LLMUsage(1, 1, 2), latency_ms=1, finish_reason="stop", raw_content="{}",
        )


def _create(client, subject="Customer intel"):
    return client.post(
        "/api/v1/inquiries",
        json={"subject": subject, "raw_text": "Nordlicht GmbH needs 1,000 ANC earbuds for Germany.", "source_type": "TEXT"},
    ).json()


def _with_extraction(client, payload=None):
    inquiry = _create(client)

    async def dependency():
        yield FakeProvider(payload)

    client.app.dependency_overrides[get_llm_provider] = dependency
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    return inquiry


# --- 模型与边界 ---------------------------------------------------------


def test_profile_is_created_empty_and_lists_what_is_missing(client):
    inquiry = _create(client)
    profile = client.get(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile').json()
    assert profile["risk_assessment"] == "UNASSESSED"
    assert profile["risk_signals"] == []
    # 线索不足时必须说明缺什么，而不是空面板（spec E.7）
    assert "legal_name" in profile["missing_fields"]
    assert "country" in profile["missing_fields"]
    assert profile["human_edited_fields"] == []


def test_no_risk_score_field_is_ever_exposed(client):
    """风险不得以分数呈现（PRODUCT_DECISIONS_V1.0 第 10 条）。"""
    inquiry = _with_extraction(client)
    body = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()
    serialized = str(body).lower()
    for forbidden in ("risk_score", "score", "probability", "confidence_score", "risk_level"):
        assert forbidden not in serialized, f"风险不得量化为 {forbidden}"
    # 只允许枚举式评估状态
    assert body["risk_assessment"] in {"UNASSESSED", "SIGNALS_FOUND", "NO_SIGNALS_FOUND"}
    for signal in body["risk_signals"]:
        assert signal["severity"] in {"INFO", "ATTENTION", "HIGH_ATTENTION"}
        assert isinstance(signal["summary"], str) and signal["summary"]


def test_absence_of_signals_is_never_reported_as_no_risk(client):
    """未评估时必须是 UNASSESSED，不能冒充"无风险"（spec E.5）。"""
    inquiry = _create(client)  # 无抽取
    body = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()
    assert body["risk_assessment"] == "UNASSESSED"
    # 即使没有可评估数据，也应指出信息不足，而不是沉默
    categories = {s["category"] for s in body["risk_signals"]}
    assert "IDENTITY_UNVERIFIED" in categories


def test_customer_claim_is_not_promoted_to_confirmed(client):
    """客户自述的公司名/国家不得标成 CONFIRMED。"""
    inquiry = _with_extraction(client)
    body = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()
    legal_name = body["fields"]["legal_name"]
    assert legal_name["value"] == "Nordlicht GmbH"
    # fixture 中该字段为 CONFIRMED，但系统必须降级
    assert legal_name["status"] == "NEEDS_CONFIRMATION"
    assert legal_name["source_category"] == "CUSTOMER_INQUIRY"
    assert legal_name["origin"] == "AI"


def test_every_populated_field_carries_a_source(client):
    inquiry = _with_extraction(client)
    body = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()
    for name, field in body["fields"].items():
        if field["value"] is not None:
            assert field["source_category"], f"{name} 有值但无来源"


def test_signals_are_generated_for_real_gaps(client):
    payload = valid_payload()
    payload["business"]["purchasing_intent"] = {"value": None, "status": "INSUFFICIENT_DATA", "evidence": None}
    inquiry = _with_extraction(client, payload)
    body = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()
    assert body["risk_assessment"] == "SIGNALS_FOUND"
    assert "INTENT_UNCLEAR" in {s["category"] for s in body["risk_signals"]}


# --- 人工优先 -----------------------------------------------------------


def test_human_correction_is_not_overwritten_by_reinvestigation(client):
    inquiry = _with_extraction(client)
    profile = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()

    edited = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile',
        headers={"If-Match": str(profile["revision"])},
        json={"fields": {"country": {"value": "Poland", "status": "CONFIRMED", "source_category": "OFFICIAL"}}},
    )
    assert edited.status_code == 200
    assert edited.json()["fields"]["country"]["origin"] == "HUMAN"

    for _ in range(3):
        client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate')

    final = client.get(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile').json()
    assert final["fields"]["country"]["value"] == "Poland"
    assert final["fields"]["country"]["origin"] == "HUMAN"
    # AI 拥有的字段仍应被刷新，保护不是"全部冻结"
    assert final["fields"]["legal_name"]["origin"] == "AI"
    assert "country" in final["human_edited_fields"]


def test_profile_edit_requires_if_match_and_rejects_stale(client):
    inquiry = _with_extraction(client)
    profile = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()

    missing = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile',
        json={"risk_note": "no header"},
    )
    assert missing.status_code == 428

    first = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile',
        headers={"If-Match": str(profile["revision"])},
        json={"risk_note": "第一次"},
    )
    assert first.status_code == 200

    stale = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile',
        headers={"If-Match": str(profile["revision"])},
        json={"risk_note": "过期写入"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"
    assert client.get(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile').json()["risk_note"] == "第一次"


def test_unknown_profile_field_is_rejected(client):
    inquiry = _with_extraction(client)
    profile = client.get(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile').json()
    response = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile',
        headers={"If-Match": str(profile["revision"])},
        json={"fields": {"invented": {"value": "x"}}},
    )
    assert response.status_code == 422


def test_clearing_a_field_is_not_recorded_as_confirmed(client):
    inquiry = _with_extraction(client)
    profile = client.get(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile').json()
    body = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile',
        headers={"If-Match": str(profile["revision"])},
        json={"fields": {"website": {"value": None, "status": "CONFIRMED"}}},
    ).json()
    assert body["fields"]["website"]["value"] is None
    assert body["fields"]["website"]["status"] == "INSUFFICIENT_DATA"


# --- 风险信号人工操作 ---------------------------------------------------


def test_human_signal_is_preserved_across_reinvestigation(client):
    inquiry = _with_extraction(client)
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate')

    created = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/risk-signals',
        json={
            "category": "PAYMENT_TERMS_UNUSUAL",
            "severity": "HIGH_ATTENTION",
            "summary": "客户要求 180 天账期，远超常规。",
            "source_category": "CUSTOMER_INQUIRY",
        },
    )
    assert created.status_code == 201
    assert created.json()["origin"] == "HUMAN"

    client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate')
    body = client.get(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile').json()
    summaries = [s["summary"] for s in body["risk_signals"]]
    assert "客户要求 180 天账期，远超常规。" in summaries


def test_acknowledged_ai_signal_survives_reinvestigation(client):
    inquiry = _with_extraction(client)
    body = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()
    signal = body["risk_signals"][0]

    acked = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/risk-signals/{signal["id"]}',
        json={"acknowledgement": "ACKNOWLEDGED"},
    )
    assert acked.status_code == 200
    assert acked.json()["acknowledgement"] == "ACKNOWLEDGED"

    client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate')
    after = client.get(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile').json()
    ids = [s["id"] for s in after["risk_signals"]]
    # 已确认的判断不得被重跑悄悄清除
    assert signal["id"] in ids


def test_blank_signal_summary_is_rejected(client):
    inquiry = _create(client)
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/risk-signals',
        json={"category": "INTENT_UNCLEAR", "summary": "   "},
    )
    assert response.status_code == 422


def test_invalid_risk_category_is_rejected(client):
    inquiry = _create(client)
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/risk-signals',
        json={"category": "CUSTOMER_IS_FRAUD", "summary": "不允许的判定"},
    )
    assert response.status_code == 422


# --- 审计与隔离 ---------------------------------------------------------


def test_customer_actions_are_audited_with_actor_type(client):
    from sqlalchemy import select
    from app.domains.audit.models import AuditLog
    from tests.conftest import TestingSession
    import uuid as uuidlib

    inquiry = _with_extraction(client)
    profile = client.post(f'/api/v1/inquiries/{inquiry["id"]}/customer-profile/investigate').json()
    client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/customer-profile',
        headers={"If-Match": str(profile["revision"])},
        json={"fields": {"country": {"value": "Germany", "status": "CONFIRMED"}}},
    )

    with TestingSession() as session:
        rows = list(session.scalars(
            select(AuditLog).where(AuditLog.inquiry_id == uuidlib.UUID(inquiry["id"]))
        ))
    actions = {row.action for row in rows}
    assert "CUSTOMER_INVESTIGATED" in actions
    assert "CUSTOMER_PROFILE_UPDATED" in actions
    investigated = next(r for r in rows if r.action == "CUSTOMER_INVESTIGATED")
    updated = next(r for r in rows if r.action == "CUSTOMER_PROFILE_UPDATED")
    assert investigated.actor_type == "AI"
    assert updated.actor_type == "HUMAN"


def test_profile_is_scoped_to_its_inquiry(client):
    first = _with_extraction(client)
    second = _create(client, "Other inquiry")
    client.post(f'/api/v1/inquiries/{first["id"]}/customer-profile/investigate')

    other = client.get(f'/api/v1/inquiries/{second["id"]}/customer-profile').json()
    assert other["inquiry_id"] == second["id"]
    assert other["risk_assessment"] == "UNASSESSED"
    assert other["fields"]["legal_name"]["value"] is None


def test_unknown_inquiry_returns_404(client):
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/v1/inquiries/{missing}/customer-profile").status_code == 404
    assert client.post(f"/api/v1/inquiries/{missing}/customer-profile/investigate").status_code == 404
