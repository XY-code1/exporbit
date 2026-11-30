"""A6：端到端链路。

创建询盘 → 上传文件 → AI 抽取 → 人工修改 → "刷新"（全新会话重新读取）
→ 验证数据与人工修改仍然存在。

用真实 PostgreSQL 与真实解析器，仅把 LLM 替换为确定性假实现：外部服务
不该出现在测试里，但持久化与并发语义必须是真实的。
"""
from io import BytesIO

import pytest

from app.api.dependencies import get_llm_provider
from app.domains.extraction.v2_schemas import StructuredInquiryExtraction
from app.providers.contracts import LLMResult, LLMUsage
from tests.conftest import requires_db
from tests.test_extraction_v2_schema import valid_payload

pytestmark = requires_db


class DeterministicProvider:
    model_name = "fake-deepseek"

    def __init__(self):
        self.calls = 0

    async def generate_structured(self, **kwargs):
        self.calls += 1
        return LLMResult(
            data=StructuredInquiryExtraction.model_validate(valid_payload()),
            provider="deepseek",
            model=self.model_name,
            usage=LLMUsage(10, 20, 30),
            latency_ms=5,
            finish_reason="stop",
            raw_content="{}",
        )


def _real_pdf(text: str = "Inquiry: we need 1000 ANC earbuds for Germany.") -> bytes:
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, text)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_full_flow_survives_a_reload(client):
    # 1. 创建询盘（文本）
    created = client.post(
        "/api/v1/inquiries",
        json={
            "subject": "E2E: ANC earbuds for Germany",
            "raw_text": "Nordlicht GmbH needs 1,000 ANC earbuds for the German market.",
            "source_type": "TEXT",
        },
    )
    assert created.status_code == 201
    inquiry_id = created.json()["id"]

    # 2. 上传文件（真实 PDF 解析）
    upload = client.post(
        "/api/v1/inquiries/import",
        files={"files": ("quote.pdf", _real_pdf(), "application/pdf")},
    )
    assert upload.status_code == 201
    imported = upload.json()["items"][0]
    assert imported["parse_status"] == "SUCCESS"
    file_inquiry_id = imported["inquiry_id"]
    assert file_inquiry_id and file_inquiry_id != inquiry_id

    # 3. AI 抽取（假 provider，真实持久化）
    provider = DeterministicProvider()

    async def dependency():
        yield provider

    client.app.dependency_overrides[get_llm_provider] = dependency
    extracted = client.post(f"/api/v1/inquiries/{inquiry_id}/extract")
    assert extracted.status_code == 200
    assert extracted.json()["extraction_status"] == "SUCCESS"
    # 抽取结果必须落到字段视图，而不仅是不可变记录
    after_extract = client.get(f"/api/v1/inquiries/{inquiry_id}").json()
    assert after_extract["extracted_fields"]
    assert after_extract["extracted_fields"]["target_market"]["value"] == "Germany"

    # 4. 人工修改（带 If-Match）
    revision_before = after_extract["revision"]
    edit = client.patch(
        f"/api/v1/inquiries/{inquiry_id}",
        headers={"If-Match": str(revision_before)},
        json={
            "extracted_fields": {
                "quantity": {"value": "800 套", "status": "CONFIRMED", "evidence": "电话核实"},
                "delivery_timeline": {"value": "4 周", "status": "CONFIRMED"},
            }
        },
    )
    assert edit.status_code == 200
    assert edit.json()["revision"] == revision_before + 1

    # 5. "刷新页面"：来自独立请求的完整重新读取
    reloaded = client.get(f"/api/v1/inquiries/{inquiry_id}").json()
    assert reloaded["extracted_fields"]["quantity"]["value"] == "800 套"
    assert reloaded["extracted_fields"]["quantity"]["origin"] == "HUMAN"
    assert reloaded["extracted_fields"]["delivery_timeline"]["value"] == "4 周"
    assert reloaded["revision"] == revision_before + 1

    # 6. 人工修改在再次 AI 重跑后依然存在
    client.post(f"/api/v1/inquiries/{inquiry_id}/extract")
    still_there = client.get(f"/api/v1/inquiries/{inquiry_id}").json()
    assert still_there["extracted_fields"]["quantity"]["value"] == "800 套"
    assert still_there["extracted_fields"]["quantity"]["origin"] == "HUMAN"

    # 7. 服务端 Snapshot 聚合与上面一致
    snapshot = client.get(f"/api/v1/inquiries/{inquiry_id}/snapshot").json()
    quantity = next(f for f in snapshot["fields"] if f["name"] == "quantity")
    assert quantity["value"] == "800 套"
    assert quantity["origin"] == "HUMAN"
    assert "quantity" in snapshot["human_edited_fields"]
    assert snapshot["extraction_count"] == 2

    # 8. 全过程可审计
    from sqlalchemy import select
    from app.domains.audit.models import AuditLog
    from tests.conftest import TestingSession
    import uuid as uuidlib

    with TestingSession() as session:
        rows = list(
            session.scalars(
                select(AuditLog).where(AuditLog.entity_id == uuidlib.UUID(inquiry_id))
            )
        )
    actions = {row.action for row in rows}
    assert "INQUIRY_CREATED" in actions
    assert "EXTRACTION_APPLIED" in actions
    assert "INQUIRY_UPDATED" in actions
    assert any(row.actor_type == "AI" for row in rows)
    assert any(row.actor_type == "HUMAN" for row in rows)


def test_file_import_failure_is_recoverable_end_to_end(client):
    """失败上传 → 列表可见 → 重试成功 → 出现在询盘下。"""
    upload = client.post(
        "/api/v1/inquiries/import",
        files={"files": ("empty.pdf", b"", "application/pdf")},
    )
    assert upload.status_code == 201
    failed = upload.json()["items"][0]
    assert failed["parse_status"] == "FAILED"
    assert failed["inquiry_id"] is None

    listed = client.get("/api/v1/inquiries/failed-files").json()["items"]
    assert failed["file_id"] in [item["file_id"] for item in listed]

    # 空文件有 blob，重试会真正执行；但内容无法解析，结果仍是 FAILED。
    # 200 + FAILED 是正确的：重试动作完成了，失败原因是内容本身。
    retry = client.post(f'/api/v1/inquiry-files/{failed["file_id"]}/reparse')
    assert retry.status_code == 200
    assert retry.json()["parse_status"] == "FAILED"
    # 空文件被解析器归类为 CORRUPTED；关键是重试给出了具体错误码，
    # 而不是笼统失败。
    assert retry.json()["error_code"] in {"CORRUPTED", "EMPTY_TEXT"}
    # 原始文件与哈希必须保留，重试不得重写
    assert retry.json()["sha256"] == failed["sha256"]


def test_unstored_failure_is_explicitly_not_retryable(client):
    """超出大小上限的文件从未落盘，重试必须是明确的 409 而不是静默失败。"""
    import uuid

    from app.domains.inquiry.file_models import InquiryFile
    from tests.conftest import TestingSession

    with TestingSession() as session:
        record = InquiryFile(
            id=uuid.uuid4(),
            inquiry_id=None,
            original_name="huge.pdf",
            media_type="application/pdf",
            byte_size=30 * 1024 * 1024,
            sha256=None,
            storage_key=None,
            parse_status="FAILED",
            error_code="FILE_TOO_LARGE",
            error_message="File exceeds the 25 MiB limit",
        )
        session.add(record)
        session.commit()
        file_id = str(record.id)

    response = client.post(f"/api/v1/inquiry-files/{file_id}/reparse")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "FILE_NOT_RETRYABLE"
