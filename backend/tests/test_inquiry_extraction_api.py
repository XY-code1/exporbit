from copy import deepcopy

from app.api.inquiries import get_llm_provider
from app.domains.extraction.v2_schemas import StructuredInquiryExtraction
from app.providers.contracts import LLMResult, LLMUsage, ProviderError, ProviderErrorCode
from tests.test_extraction_v2_schema import valid_payload
from tests.conftest import requires_db

pytestmark = requires_db


class FakeProvider:
    model_name = "fake-deepseek"
    def __init__(self, error=None): self.error = error
    async def generate_structured(self, **kwargs):
        if self.error: raise self.error
        return LLMResult(data=StructuredInquiryExtraction.model_validate(valid_payload()), provider="deepseek", model=self.model_name, usage=LLMUsage(10,20,30), latency_ms=5, finish_reason="stop", raw_content="{}")


def create_inquiry(client):
    return client.post("/api/v1/inquiries", json={"subject":"RFQ","raw_text":"Nordlicht GmbH needs 1,000 ANC earbuds for Germany.","source_type":"TEXT"}).json()


def override(provider):
    async def dependency(): yield provider
    return dependency


def test_successful_extraction_persists_and_preserves_original(client):
    inquiry = create_inquiry(client)
    original = deepcopy(inquiry)
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    first = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    second = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    assert first.status_code == 200
    assert first.json()["extraction_status"] == "SUCCESS"
    assert first.json()["extraction_id"] != second.json()["extraction_id"]
    detail = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()
    assert detail["raw_text"] == original["raw_text"]
    assert detail["revision"] == original["revision"]


def test_timeout_and_unavailable_are_classified_and_persisted(client):
    inquiry = create_inquiry(client)
    for code in (ProviderErrorCode.TIMEOUT, ProviderErrorCode.UNAVAILABLE):
        client.app.dependency_overrides[get_llm_provider] = override(FakeProvider(ProviderError(code, "failed", retryable=True)))
        response = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
        assert response.status_code == 200
        assert response.json()["extraction_status"] == "FAILED"
        assert response.json()["error_code"] == code.value


def test_successful_extraction_populates_inquiry_field_view(client):
    inquiry = create_inquiry(client)
    assert inquiry["extracted_fields"] == {}
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())

    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    detail = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()
    fields = detail["extracted_fields"]
    # 抽取成功后字段视图不再为空（A2 之前永久是 {}）。
    assert fields, "extracted_fields must be populated after a successful extraction"
    assert set(fields) == {
        "customer_need", "quantity", "target_market",
        "customization_needs", "delivery_timeline", "price_terms",
    }
    assert fields["customer_need"]["value"] == "ANC earbuds"
    assert fields["quantity"]["value"] == "1000 units"
    assert fields["target_market"]["value"] == "Germany"
    # AI 写入的字段归 AI 所有，否则重跑会被自己锁死。
    assert all(field["origin"] == "AI" for field in fields.values())
    # 原文与 revision 不受抽取影响。
    assert detail["raw_text"] == inquiry["raw_text"]
    assert detail["revision"] == inquiry["revision"]


def test_failed_extraction_does_not_touch_the_field_view(client):
    inquiry = create_inquiry(client)
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    before = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()["extracted_fields"]
    assert before

    client.app.dependency_overrides[get_llm_provider] = override(
        FakeProvider(ProviderError(ProviderErrorCode.UNAVAILABLE, "unavailable", retryable=True))
    )
    failed = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    assert failed.json()["extraction_status"] == "FAILED"
    after = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()["extracted_fields"]
    # 失败不得清空或降级既有事实（docs/PROVIDER_DESIGN.md:31）。
    assert after == before


def test_human_edited_field_is_never_overwritten_by_reextraction(client):
    """人工编辑保护必须在真实抽取路径上成立。

    若归并被绕过，本用例失败——这是 A2 可证伪性的核心。
    """
    from uuid import UUID
    from sqlalchemy import update
    from app.domains.inquiry.models import Inquiry
    from tests.conftest import TestingSession

    inquiry = create_inquiry(client)
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    # 模拟人工确认：origin=HUMAN 的值与 AI 提案不同。
    human_fields = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()["extracted_fields"]
    human_fields["quantity"] = {
        "value": "800 套", "status": "CONFIRMED", "origin": "HUMAN", "evidence": "电话核实",
    }
    with TestingSession() as session:
        session.execute(
            update(Inquiry).where(Inquiry.id == UUID(inquiry["id"])).values(extracted_fields=human_fields)
        )
        session.commit()

    for _ in range(3):
        client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    final = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()["extracted_fields"]
    assert final["quantity"]["value"] == "800 套"
    assert final["quantity"]["origin"] == "HUMAN"
    # 同时确认 AI 拥有的字段仍在正常刷新，保护不是"全部冻结"。
    assert final["target_market"]["value"] == "Germany"
    assert final["target_market"]["origin"] == "AI"


def test_patch_edited_field_survives_reextraction(client):
    """人工编辑经 PATCH 落库后，真实抽取路径不得覆盖（P1-1 接线后的保护闭环）。"""
    inquiry = create_inquiry(client)
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    edited = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": str(inquiry["revision"])},
        json={"extracted_fields": {"quantity": {"value": "800 套", "status": "CONFIRMED", "evidence": "电话核实"}}},
    )
    assert edited.status_code == 200
    assert edited.json()["extracted_fields"]["quantity"]["origin"] == "HUMAN"

    for _ in range(2):
        client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    fields = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()["extracted_fields"]
    assert fields["quantity"]["value"] == "800 套"
    assert fields["quantity"]["origin"] == "HUMAN"
    # AI 拥有的字段仍正常刷新，保护不是全盘冻结。
    assert fields["target_market"]["value"] == "Germany"
    assert fields["target_market"]["origin"] == "AI"


def test_extraction_preserves_unknown_persisted_keys(client):
    from uuid import UUID
    from sqlalchemy import update
    from app.domains.inquiry.models import Inquiry
    from tests.conftest import TestingSession

    inquiry = create_inquiry(client)
    with TestingSession() as session:
        session.execute(
            update(Inquiry).where(Inquiry.id == UUID(inquiry["id"])).values(
                extracted_fields={"custom_note": "人工备注"}
            )
        )
        session.commit()

    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')

    fields = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()["extracted_fields"]
    assert fields["custom_note"] == "人工备注"
    assert fields["customer_need"]["value"] == "ANC earbuds"


def test_extraction_does_not_change_subject_or_revision(client):
    inquiry = create_inquiry(client)
    before = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    after = client.get(f'/api/v1/inquiries/{inquiry["id"]}').json()
    assert after["subject"] == before["subject"]
    assert after["revision"] == before["revision"]
    assert after["raw_text"] == before["raw_text"]


def test_latest_and_history_are_empty_before_first_extraction(client):
    inquiry = create_inquiry(client)

    latest = client.get(f'/api/v1/inquiries/{inquiry["id"]}/extractions/latest')
    history = client.get(f'/api/v1/inquiries/{inquiry["id"]}/extractions')

    assert latest.status_code == 200
    assert latest.json() is None
    assert history.status_code == 200
    assert history.json() == {"items": [], "total": 0}


def test_latest_and_history_include_failed_retry_records(client):
    inquiry = create_inquiry(client)
    client.app.dependency_overrides[get_llm_provider] = override(
        FakeProvider(ProviderError(ProviderErrorCode.TIMEOUT, "timed out", retryable=True))
    )
    failed = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    assert failed.status_code == 200
    assert failed.json()["extraction_status"] == "FAILED"
    assert failed.json()["structured_data"] is None

    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    retried = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    assert retried.status_code == 200
    assert retried.json()["extraction_status"] == "SUCCESS"

    latest = client.get(f'/api/v1/inquiries/{inquiry["id"]}/extractions/latest')
    history = client.get(f'/api/v1/inquiries/{inquiry["id"]}/extractions')
    record = client.get(
        f'/api/v1/inquiries/{inquiry["id"]}/extractions/{failed.json()["extraction_id"]}'
    )

    assert latest.json() == retried.json()
    assert history.json()["total"] == 2
    assert [item["extraction_status"] for item in history.json()["items"]] == ["SUCCESS", "FAILED"]
    assert history.json()["items"][0]["extraction_id"] == retried.json()["extraction_id"]
    assert record.json() == failed.json()


def test_extraction_reads_return_not_found_for_unknown_inquiry_or_record(client):
    missing_inquiry_id = "00000000-0000-0000-0000-000000000001"
    assert client.get(f"/api/v1/inquiries/{missing_inquiry_id}/extractions/latest").status_code == 404
    assert client.get(f"/api/v1/inquiries/{missing_inquiry_id}/extractions").status_code == 404

    inquiry = create_inquiry(client)
    missing_extraction_id = "00000000-0000-0000-0000-000000000002"
    response = client.get(
        f'/api/v1/inquiries/{inquiry["id"]}/extractions/{missing_extraction_id}'
    )
    assert response.status_code == 404


def test_repeated_retries_are_all_readable_and_latest_failure_is_not_hidden(client):
    inquiry = create_inquiry(client)
    base = f'/api/v1/inquiries/{inquiry["id"]}'
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    first = client.post(f'{base}/extract').json()
    second = client.post(f'{base}/extract').json()
    client.app.dependency_overrides[get_llm_provider] = override(
        FakeProvider(ProviderError(ProviderErrorCode.UNAVAILABLE, "unavailable", retryable=True))
    )
    failed = client.post(f'{base}/extract').json()

    # Reads must not instantiate or call a provider, including when no key is configured.
    def fail_if_provider_is_requested():
        raise AssertionError("Reading extraction history must not use the LLM provider")
    client.app.dependency_overrides[get_llm_provider] = fail_if_provider_is_requested
    assert client.get(f'{base}/extractions/latest').json() == failed
    history = client.get(f'{base}/extractions').json()
    assert history == {"items": [failed, second, first], "total": 3}
    assert len({item['extraction_id'] for item in history['items']}) == 3
    for item in history['items']:
        assert client.get(f'{base}/extractions/{item["extraction_id"]}').json() == item


def test_extraction_record_is_scoped_to_its_inquiry(client):
    inquiry = create_inquiry(client)
    other = client.post('/api/v1/inquiries', json={
        'subject': 'Another RFQ', 'raw_text': 'Another buyer requests a different product.', 'source_type': 'TEXT',
    }).json()
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    record = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract').json()
    response = client.get(f'/api/v1/inquiries/{other["id"]}/extractions/{record["extraction_id"]}')
    assert response.status_code == 404
    assert response.json()['error']['code'] == 'EXTRACTION_NOT_FOUND'
    assert client.get(f'/api/v1/inquiries/{other["id"]}/extractions').json() == {'items': [], 'total': 0}


def test_latest_and_history_have_identical_stable_order_when_timestamps_tie(client):
    from datetime import datetime, timezone
    from uuid import UUID
    from sqlalchemy import update
    from app.domains.extraction.models import InquiryExtractionRecord
    from tests.conftest import TestingSession

    inquiry = create_inquiry(client)
    client.app.dependency_overrides[get_llm_provider] = override(FakeProvider())
    records = [client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract').json() for _ in range(3)]
    with TestingSession() as session:
        session.execute(update(InquiryExtractionRecord).where(
            InquiryExtractionRecord.inquiry_id == UUID(inquiry['id'])
        ).values(created_at=datetime(2026, 11, 18, tzinfo=timezone.utc)))
        session.commit()
    expected_ids = sorted((item['extraction_id'] for item in records), reverse=True)
    history = client.get(f'/api/v1/inquiries/{inquiry["id"]}/extractions').json()
    latest = client.get(f'/api/v1/inquiries/{inquiry["id"]}/extractions/latest').json()
    assert [item['extraction_id'] for item in history['items']] == expected_ids
    assert latest == history['items'][0]
