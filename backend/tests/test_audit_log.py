"""审计日志：谁、何时、改前、改后、动作类型，且必须与业务同事务。"""
import pytest
from sqlalchemy import select

from app.domains.audit.models import AuditLog
from app.domains.inquiry.models import Inquiry
from tests.conftest import TestingSession, requires_db

pytestmark = requires_db


def _audit_rows(inquiry_id):
    with TestingSession() as session:
        return list(
            session.scalars(
                select(AuditLog).where(AuditLog.inquiry_id == inquiry_id).order_by(AuditLog.created_at)
            )
        )


def _create(client, subject="Audit subject"):
    return client.post(
        "/api/v1/inquiries",
        json={"subject": subject, "raw_text": "We need 1,000 ANC earbuds for Germany.", "source_type": "TEXT"},
    ).json()


def test_create_writes_one_audit_row_with_actor_and_after_state(client):
    inquiry = _create(client)
    rows = _audit_rows(inquiry["id"])
    assert len(rows) == 1
    row = rows[0]
    assert row.action == "INQUIRY_CREATED"
    assert row.actor_type == "HUMAN"
    assert row.actor_id  # never empty: "who" is mandatory
    assert row.created_at is not None
    assert row.after_json["subject"] == inquiry["subject"]
    assert row.before_json is None


def test_update_records_before_and_after(client):
    inquiry = _create(client)
    response = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}',
        headers={"If-Match": "1"},
        json={"subject": "Changed subject"},
    )
    assert response.status_code == 200
    rows = _audit_rows(inquiry["id"])
    updated = [r for r in rows if r.action == "INQUIRY_UPDATED"]
    assert len(updated) == 1
    assert updated[0].before_json["subject"] == inquiry["subject"]
    assert updated[0].after_json["subject"] == "Changed subject"


def test_request_id_is_preserved_for_traceability(client):
    response = client.post(
        "/api/v1/inquiries",
        headers={"X-Request-ID": "req-abc-123"},
        json={"subject": "Traced", "raw_text": "We need 500 units please.", "source_type": "TEXT"},
    )
    row = _audit_rows(response.json()["id"])[0]
    assert row.request_id == "req-abc-123"


def test_audit_is_written_in_the_same_transaction_as_the_business_change(client):
    """业务写入失败时不能留下审计行，反之亦然。

    通过制造一次提交失败来验证：审计行与业务行要么都落库，要么都不落库。
    """
    from app.domains.audit.repository import AuditRecorder

    inquiry = _create(client)
    before_count = len(_audit_rows(inquiry["id"]))

    with TestingSession() as session:
        recorder = AuditRecorder(session)
        recorder.record(
            action="INQUIRY_UPDATED",
            entity_type="inquiry",
            inquiry_id=inquiry["id"],
            before={"subject": "x"},
            after={"subject": "y"},
        )
        # 模拟业务侧失败：不提交，直接回滚
        session.rollback()

    assert len(_audit_rows(inquiry["id"])) == before_count, "rollback must discard the audit row too"


def test_audit_survives_inquiry_deletion(client):
    """审计应比被审计对象活得久（inquiry_id SET NULL），不是 CASCADE。"""
    inquiry = _create(client)
    with TestingSession() as session:
        session.execute(Inquiry.__table__.delete().where(Inquiry.id == inquiry["id"]))
        session.commit()
        remaining = list(session.scalars(select(AuditLog).where(AuditLog.entity_id == inquiry["id"])))
    assert remaining, "deleting the inquiry must not erase its audit trail"
    assert remaining[0].inquiry_id is None


def test_actor_type_separates_human_from_ai(client):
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

    rows = _audit_rows(inquiry["id"])
    extraction_rows = [r for r in rows if r.action == "EXTRACTION_APPLIED"]
    assert len(extraction_rows) == 1
    # AI 的写入必须与人工写入区分，否则无法回答"谁改的"
    assert extraction_rows[0].actor_type == "AI"
    assert rows[0].actor_type == "HUMAN"
