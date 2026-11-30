"""阶段 2 补充：五维匹配的重新评估与 UNKNOWN 不被提升。

上游已覆盖初次匹配与人工编辑；这里补两个缺口：
1. 匹配原先只在 add_match 时算一次，AI 重跑后维度会过期。
2. "UNKNOWN 不得自动当作 MATCH" 是验收标准，需要被显式镀死。
"""
import pytest
from sqlalchemy import update

from app.domains.extraction.models import InquiryExtractionRecord
from app.domains.product.schemas import DIMENSIONS
from tests.conftest import TestingSession, requires_db
from tests.test_extraction_v2_schema import valid_payload

pytestmark = requires_db


def _create(client):
    return client.post(
        "/api/v1/inquiries",
        json={"subject": "Match RFQ", "raw_text": "Buyer needs ANC earbuds for Germany.", "source_type": "TEXT"},
    ).json()


def _store_extraction(inquiry_id, *, quantity=1000, customization=None, certifications=None, specs=None):
    """直接写一条成功抽取记录，避免依赖 LLM。"""
    payload = valid_payload()
    product = payload["products"][0]
    product["quantity"] = {"value": quantity, "status": "CONFIRMED", "evidence": str(quantity)}
    product["customization_requirements"] = {
        "value": customization, "status": "CONFIRMED" if customization else "INSUFFICIENT_DATA", "evidence": None,
    }
    product["certification_requirements"] = {
        "value": certifications, "status": "CONFIRMED" if certifications else "INSUFFICIENT_DATA", "evidence": None,
    }
    if specs is not None:
        product["specifications"] = {"value": specs, "status": "CONFIRMED", "evidence": None}
    with TestingSession() as session:
        session.add(InquiryExtractionRecord(
            inquiry_id=inquiry_id, llm_run_id=None, structured_data=payload,
            status="SUCCESS", provider_code="deepseek", model="test-model", error_code=None,
        ))
        session.commit()


def test_unknown_dimension_is_never_promoted_to_overall_match(client):
    """只要有一个维度是 UNKNOWN，整体就不能是 MATCH。"""
    inquiry = _create(client)
    _store_extraction(inquiry["id"], quantity=1000, customization=["Logo 丝印"])
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": "TP-E100"}
    ).json()

    statuses = {name: d["status"] for name, d in match["dimension_results"].items()}
    assert "UNKNOWN" in statuses.values(), "本场景应至少有一个维度无法判断"
    assert match["overall_status"] != "MATCH"


def test_every_dimension_only_uses_three_states(client):
    inquiry = _create(client)
    _store_extraction(inquiry["id"])
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": "TP-E100"}
    ).json()
    assert set(match["dimension_results"]) == set(DIMENSIONS)
    for name, result in match["dimension_results"].items():
        assert result["status"] in {"MATCH", "MISMATCH", "UNKNOWN"}, name


def test_overall_becomes_match_only_when_all_five_match(client):
    inquiry = _create(client)
    _store_extraction(inquiry["id"], quantity=1000)
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": "TP-E100"}
    ).json()

    revision = match["revision"]
    for dimension in DIMENSIONS:
        response = client.patch(
            f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}',
            headers={"If-Match": str(revision)},
            json={"dimension": dimension, "status": "MATCH", "note": "人工核实通过"},
        )
        assert response.status_code == 200
        revision = response.json()["revision"]

    assert response.json()["overall_status"] == "MATCH"


def test_reevaluate_refreshes_stale_ai_dimensions(client):
    """匹配建立后再抽取，重算应更新 AI 维度。"""
    inquiry = _create(client)
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": "TP-E100"}
    ).json()
    # 无抽取时 MOQ 无法判断
    assert match["dimension_results"]["moq"]["status"] == "UNKNOWN"

    _store_extraction(inquiry["id"], quantity=1000)
    refreshed = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}/reevaluate'
    )
    assert refreshed.status_code == 200
    # 1000 >= MOQ 500
    assert refreshed.json()["dimension_results"]["moq"]["status"] == "MATCH"


def test_reevaluate_preserves_human_confirmed_dimensions(client):
    """重算不得丢弃人工确认的维度。"""
    inquiry = _create(client)
    _store_extraction(inquiry["id"], quantity=1000, certifications=["CE"])
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": "TP-E100"}
    ).json()

    confirmed = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}',
        headers={"If-Match": str(match["revision"])},
        json={"dimension": "certification", "status": "MATCH", "note": "已核对证书型号覆盖"},
    ).json()
    assert confirmed["dimension_results"]["certification"]["origin"] == "HUMAN"

    for _ in range(3):
        body = client.post(
            f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}/reevaluate'
        ).json()

    certification = body["dimension_results"]["certification"]
    assert certification["status"] == "MATCH"
    assert certification["origin"] == "HUMAN"
    assert certification["rationale"] == "已核对证书型号覆盖"
    # AI 维度仍在正常刷新
    assert body["dimension_results"]["moq"]["origin"] == "AI"


def test_reevaluate_is_scoped_and_validated(client):
    inquiry = _create(client)
    other = client.post(
        "/api/v1/inquiries",
        json={"subject": "Other", "raw_text": "Another buyer with other needs.", "source_type": "TEXT"},
    ).json()
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": "TP-E100"}
    ).json()

    cross = client.post(
        f'/api/v1/inquiries/{other["id"]}/product-matches/{match["id"]}/reevaluate'
    )
    assert cross.status_code == 404
    assert cross.json()["error"]["code"] == "MATCH_NOT_FOUND"


def test_multi_product_multi_inquiry_relations_stay_correct(client):
    """询盘↔产品多对多，且 (inquiry, product) 唯一。"""
    first = _create(client)
    second = _create(client)
    _store_extraction(first["id"], quantity=1000)
    _store_extraction(second["id"], quantity=600)

    for inquiry in (first, second):
        for sku in ("TP-E100", "TP-E200"):
            created = client.post(
                f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": sku}
            )
            assert created.status_code == 201

    duplicate = client.post(
        f'/api/v1/inquiries/{first["id"]}/product-matches', json={"sku": "TP-E100"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "MATCH_EXISTS"

    first_matches = client.get(f'/api/v1/inquiries/{first["id"]}/product-matches').json()["items"]
    second_matches = client.get(f'/api/v1/inquiries/{second["id"]}/product-matches').json()["items"]
    assert len(first_matches) == 2
    assert len(second_matches) == 2
    # 同一产品在不同询盘下可得出不同结论（600 < MOQ 1000）
    e200_second = next(m for m in second_matches if m["product"]["sku"] == "TP-E200")
    assert e200_second["dimension_results"]["moq"]["status"] == "MISMATCH"


def test_no_numeric_match_score_is_exposed(client):
    """匹配只用三态，不得出现评分。"""
    inquiry = _create(client)
    _store_extraction(inquiry["id"], quantity=1000)
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches', json={"sku": "TP-E100"}
    ).json()
    serialized = str(match).lower()
    for forbidden in ("match_score", "score", "percentage", "confidence_score"):
        assert forbidden not in serialized, f"匹配不得量化为 {forbidden}"
