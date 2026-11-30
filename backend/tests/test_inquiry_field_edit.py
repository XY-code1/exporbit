"""A4：字段级人工编辑、origin=HUMAN、If-Match/409、Snapshot 聚合。"""
import pytest

from tests.conftest import requires_db

pytestmark = requires_db


def _create(client, subject="Edit subject"):
    return client.post(
        "/api/v1/inquiries",
        json={"subject": subject, "raw_text": "We need 1,000 ANC earbuds for Germany.", "source_type": "TEXT"},
    ).json()


def test_field_edit_sets_origin_human_and_bumps_revision(client):
    inquiry = _create(client)
    response = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"extracted_fields": {"quantity": {"value": "800 套", "status": "CONFIRMED", "evidence": "电话核实"}}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["revision"] == 2
    field = body["extracted_fields"]["quantity"]
    assert field["value"] == "800 套"
    assert field["origin"] == "HUMAN"


def test_stale_if_match_returns_409_and_leaves_value_untouched(client):
    inquiry = _create(client)
    first = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"extracted_fields": {"quantity": {"value": "800 套"}}},
    )
    assert first.status_code == 200

    stale = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"extracted_fields": {"quantity": {"value": "999 套"}}},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"
    # 冲突时不得写入
    current = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()
    assert current["extracted_fields"]["quantity"]["value"] == "800 套"


def test_missing_if_match_returns_428(client):
    inquiry = _create(client)
    response = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        json={"extracted_fields": {"quantity": {"value": "1"}}},
    )
    assert response.status_code == 428
    assert response.json()["error"]["code"] == "REVISION_REQUIRED"


def test_unknown_field_name_is_rejected(client):
    inquiry = _create(client)
    response = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"extracted_fields": {"invented_field": {"value": "x"}}},
    )
    assert response.status_code == 422


def test_human_field_survives_ai_reextraction_through_the_api(client):
    """A2 的保护必须在 A4 的人工编辑之后仍然成立。"""
    from app.api.dependencies import get_llm_provider
    from app.providers.contracts import LLMResult, LLMUsage
    from app.domains.extraction.v2_schemas import StructuredInquiryExtraction
    from tests.test_extraction_v2_schema import valid_payload

    class FakeProvider:
        model_name = "fake-deepseek"

        async def generate_structured(self, **kwargs):
            return LLMResult(
                data=StructuredInquiryExtraction.model_validate(valid_payload()),
                provider="deepseek", model=self.model_name,
                usage=LLMUsage(1, 1, 2), latency_ms=1, finish_reason="stop", raw_content="{}",
            )

    async def dependency():
        yield FakeProvider()

    inquiry = _create(client)
    client.app.dependency_overrides[get_llm_provider] = dependency
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"extracted_fields": {"quantity": {"value": "800 套", "status": "CONFIRMED"}}},
    )

    for _ in range(3):
        client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    fields = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()["extracted_fields"]
    assert fields["quantity"]["value"] == "800 套"
    assert fields["quantity"]["origin"] == "HUMAN"
    # AI 拥有的字段仍应可刷新，保护不是"全部冻结"
    assert fields["target_market"]["origin"] == "AI"


def test_clearing_a_field_is_not_recorded_as_confirmed(client):
    inquiry = _create(client)
    response = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"extracted_fields": {"quantity": {"value": None, "status": "CONFIRMED"}}},
    )
    assert response.status_code == 200
    field = response.json()["extracted_fields"]["quantity"]
    assert field["value"] is None
    assert field["status"] == "INSUFFICIENT_DATA"


def test_snapshot_aggregate_reports_fields_counts_and_human_edits(client):
    inquiry = _create(client)
    client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"extracted_fields": {"target_market": {"value": "Germany", "status": "CONFIRMED"}}},
    )

    snapshot = client.get(f'/api/v1/inquiries/{inquiry["id"]}/snapshot').json()
    assert snapshot["inquiry_id"] == inquiry["id"]
    assert snapshot["revision"] == 2
    names = [f["name"] for f in snapshot["fields"]]
    assert names == [
        "customer_need", "quantity", "target_market",
        "customization_needs", "delivery_timeline", "price_terms",
    ]
    assert "target_market" in snapshot["human_edited_fields"]
    # 未填字段必须被如实报告为缺失，而不是编造
    assert "quantity" in snapshot["missing_fields"]
    assert snapshot["extraction_count"] == 0
    assert snapshot["evidence_count"] == 0


def test_snapshot_404_for_unknown_inquiry(client):
    response = client.get("/api/v1/inquiries/00000000-0000-0000-0000-000000000000/snapshot")
    assert response.status_code == 404
