"""A5：失败文件重试、未关联失败文件查询、原始文件与 sha256 保留。"""
import uuid

import pytest

from app.core.config import settings
from app.domains.inquiry.file_models import InquiryFile
from tests.conftest import TestingSession, requires_db

pytestmark = requires_db


def _valid_pdf() -> bytes:
    """生成一份真实可解析的 PDF，避免用伪造字节让测试假通过。"""
    from io import BytesIO

    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for page in range(1):
        pdf.drawString(72, 720, f"Inquiry page {page}: we need 1000 ANC earbuds for Germany.")
    pdf.save()
    return buffer.getvalue()


PDF_LIKE = _valid_pdf()


def _make_failed_file(*, with_blob: bool, error_code: str = "PARSER_ERROR"):
    """直接造一条失败记录，绕开上传路径的耗时。"""
    import hashlib

    storage_key = uuid.uuid4().hex if with_blob else None
    if with_blob:
        settings.file_storage_path.mkdir(parents=True, exist_ok=True)
        (settings.file_storage_path / storage_key).write_bytes(PDF_LIKE)

    with TestingSession() as session:
        record = InquiryFile(
            id=uuid.uuid4(),
            inquiry_id=None,
            original_name="quote.pdf",
            media_type="application/pdf",
            byte_size=len(PDF_LIKE),
            sha256=hashlib.sha256(PDF_LIKE).hexdigest(),
            storage_key=storage_key,
            parse_status="FAILED",
            parsed_document=None,
            error_code=error_code,
            error_message="transient parse failure",
        )
        session.add(record)
        session.commit()
        return str(record.id), record.sha256


def test_failed_unlinked_files_are_listable(client):
    file_id, sha = _make_failed_file(with_blob=True)
    response = client.get("/api/v1/inquiries/failed-files")
    assert response.status_code == 200
    ids = [item["file_id"] for item in response.json()["items"]]
    # 没有这个端点，失败上传在 UI 关闭后就永久不可见
    assert file_id in ids
    item = next(i for i in response.json()["items"] if i["file_id"] == file_id)
    assert item["parse_status"] == "FAILED"
    assert item["sha256"] == sha
    assert item["inquiry_id"] is None


def test_reparse_recovers_and_links_an_inquiry(client):
    file_id, sha = _make_failed_file(with_blob=True)
    response = client.post(f"/api/v1/inquiry-files/{file_id}/reparse")
    assert response.status_code == 200
    body = response.json()
    assert body["parse_status"] == "SUCCESS"
    assert body["inquiry_id"], "a successful re-parse must create and link an inquiry"
    # 原始文件与哈希不得被重写
    assert body["sha256"] == sha
    assert body["file_id"] == file_id

    created = client.get(f'/api/v1/inquiries/{body["inquiry_id"]}')
    assert created.status_code == 200
    assert created.json()["source_type"] == "PDF"


def test_reparse_without_blob_is_not_retryable(client):
    file_id, _ = _make_failed_file(with_blob=False, error_code="FILE_TOO_LARGE")
    response = client.post(f"/api/v1/inquiry-files/{file_id}/reparse")
    assert response.status_code == 409
    # 必须说明原因，而不是笼统失败
    assert response.json()["error"]["code"] == "FILE_NOT_RETRYABLE"


def test_reparse_of_successful_file_is_rejected(client):
    file_id, _ = _make_failed_file(with_blob=True)
    first = client.post(f"/api/v1/inquiry-files/{file_id}/reparse")
    assert first.status_code == 200
    second = client.post(f"/api/v1/inquiry-files/{file_id}/reparse")
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "FILE_ALREADY_PARSED"


def test_reparse_unknown_file_returns_404(client):
    response = client.post(f"/api/v1/inquiry-files/{uuid.uuid4()}/reparse")
    assert response.status_code == 404


def test_reparse_is_audited(client):
    from sqlalchemy import select
    from app.domains.audit.models import AuditLog

    file_id, _ = _make_failed_file(with_blob=True)
    client.post(f"/api/v1/inquiry-files/{file_id}/reparse")

    with TestingSession() as session:
        rows = list(session.scalars(select(AuditLog).where(AuditLog.entity_id == uuid.UUID(file_id))))
    assert rows, "re-parsing must be attributable"
    assert rows[0].action == "FILE_REPARSED"
    assert rows[0].after_json["parse_status"] == "SUCCESS"
