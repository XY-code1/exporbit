"""游标分页与上传限制下发。"""
import pytest

from tests.conftest import requires_db

pytestmark = requires_db


def _create(client, n: int):
    ids = []
    for i in range(n):
        ids.append(
            client.post(
                "/api/v1/inquiries",
                json={"subject": f"Inquiry {i:02d}", "raw_text": f"Body for inquiry number {i:02d}.", "source_type": "TEXT"},
            ).json()["id"]
        )
    return ids


def test_cursor_pagination_walks_every_row_exactly_once(client):
    created = _create(client, 7)
    seen, cursor, pages = [], None, 0
    while True:
        params = {"limit": 3}
        if cursor:
            params["cursor"] = cursor
        body = client.get("/api/v1/inquiries", params=params).json()
        seen.extend(item["id"] for item in body["items"])
        pages += 1
        cursor = body["next_cursor"]
        if not cursor:
            break
        assert pages < 10, "pagination did not terminate"

    assert sorted(seen) == sorted(created)
    assert len(seen) == len(set(seen)), "a row must not repeat across pages"
    assert pages == 3  # 3 + 3 + 1


def test_next_cursor_is_null_on_the_last_page(client):
    _create(client, 2)
    body = client.get("/api/v1/inquiries", params={"limit": 10}).json()
    assert len(body["items"]) == 2
    assert body["next_cursor"] is None


def test_malformed_cursor_returns_422(client):
    response = client.get("/api/v1/inquiries", params={"cursor": "not-a-cursor"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_CURSOR"


def test_pagination_is_stable_when_timestamps_tie(client):
    """同一 updated_at 下靠 id 兜底，否则会跳行或重行。"""
    from datetime import datetime, timezone
    from sqlalchemy import update
    from app.domains.inquiry.models import Inquiry
    from tests.conftest import TestingSession

    created = _create(client, 5)
    with TestingSession() as session:
        session.execute(update(Inquiry).values(updated_at=datetime(2026, 11, 30, tzinfo=timezone.utc)))
        session.commit()

    seen, cursor = [], None
    while True:
        params = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        body = client.get("/api/v1/inquiries", params=params).json()
        seen.extend(item["id"] for item in body["items"])
        cursor = body["next_cursor"]
        if not cursor:
            break

    assert sorted(seen) == sorted(created)
    assert len(seen) == len(set(seen))


def test_upload_limits_come_from_the_server(client):
    body = client.get("/api/v1/inquiries/upload-limits").json()
    assert body["max_file_bytes"] == 25 * 1024 * 1024
    assert body["max_files_per_batch"] == 10
    # 前端不再自己维护这份清单
    assert ".pdf" in body["supported_extensions"]
    assert ".eml" in body["supported_extensions"]


def test_upload_limits_match_the_import_route_constants(client):
    from app.providers.documents.contracts import MAX_FILE_BYTES
    from app.application.inquiry_file_import_service import MAX_IMPORT_FILES

    body = client.get("/api/v1/inquiries/upload-limits").json()
    assert body["max_file_bytes"] == MAX_FILE_BYTES
    assert body["max_files_per_batch"] == MAX_IMPORT_FILES
