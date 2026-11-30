"""Evidence 编辑/删除与 Insight 更新的约束。"""
import pytest

from tests.conftest import requires_db

pytestmark = requires_db


def _setup(client):
    inquiry = client.post(
        "/api/v1/inquiries",
        json={"subject": "Evidence subject", "raw_text": "We need 500 wireless earbuds for Poland.", "source_type": "TEXT"},
    ).json()
    evidence = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/evidence',
        json={
            "kind": "MANUAL",
            "title": "Supplier call notes",
            "content": "Buyer confirmed MOQ 500 and asked about CE scope.",
            "source_category": "CUSTOMER_INQUIRY",
        },
    ).json()["evidence"]
    return inquiry, evidence


def test_evidence_metadata_can_be_edited(client):
    inquiry, evidence = _setup(client)
    response = client.patch(
        f'/api/v1/evidence/{evidence["id"]}',
        json={"title": "Renamed note", "credibility_status": "CONFIRMED"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Renamed note"
    assert body["credibility_status"] == "CONFIRMED"
    # 快照不可变：编辑元数据不得改变作为证据的原文与哈希
    assert body["captured_text"] == evidence["captured_text"]
    assert body["content_hash"] == evidence["content_hash"]


def test_editing_evidence_is_audited(client):
    from sqlalchemy import select
    from app.domains.audit.models import AuditLog
    from tests.conftest import TestingSession

    inquiry, evidence = _setup(client)
    client.patch(f'/api/v1/evidence/{evidence["id"]}', json={"credibility_status": "CONFIRMED"})

    with TestingSession() as session:
        rows = list(session.scalars(select(AuditLog).where(AuditLog.entity_id == evidence["id"])))
    assert rows
    assert rows[0].action == "EVIDENCE_UPDATED"
    assert rows[0].before_json["credibility_status"] != "CONFIRMED"
    assert rows[0].after_json["credibility_status"] == "CONFIRMED"


def test_empty_evidence_update_is_rejected(client):
    _, evidence = _setup(client)
    response = client.patch(f'/api/v1/evidence/{evidence["id"]}', json={})
    assert response.status_code == 422


def test_evidence_in_use_cannot_be_deleted(client):
    inquiry, evidence = _setup(client)
    created = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/insights',
        json={
            "statement": "Buyer is price-sensitive but volume is real.",
            "status": "INFERRED",
            "evidence_links": [{"evidence_id": evidence["id"], "support_type": "SUPPORTS"}],
        },
    )
    assert created.status_code == 201

    response = client.delete(f'/api/v1/evidence/{evidence["id"]}')
    assert response.status_code == 409
    # 必须说明是哪条洞察阻止了删除，而不是笼统 409
    error = response.json()["error"]
    assert error["code"] == "EVIDENCE_IN_USE"
    assert error["details"]["insight_ids"]


def test_unreferenced_evidence_can_be_deleted(client):
    _, evidence = _setup(client)
    response = client.delete(f'/api/v1/evidence/{evidence["id"]}')
    assert response.status_code == 204
    assert client.get(f'/api/v1/evidence/{evidence["id"]}').status_code == 404


def test_insight_can_be_updated_with_revision_guard(client):
    inquiry, evidence = _setup(client)
    insight = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/insights',
        json={
            "statement": "Initial belief.",
            "status": "INFERRED",
            "evidence_links": [{"evidence_id": evidence["id"], "support_type": "SUPPORTS"}],
        },
    ).json()

    updated = client.patch(
        f'/api/v1/insights/{insight["id"]}',
        headers={"If-Match": str(insight["revision"])},
        json={"statement": "Refined belief.", "status": "CONFIRMED"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["statement"] == "Refined belief."
    assert body["status"] == "CONFIRMED"
    assert body["revision"] == insight["revision"] + 1


def test_stale_insight_update_returns_409(client):
    inquiry, evidence = _setup(client)
    insight = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/insights',
        json={
            "statement": "Initial belief.",
            "status": "INFERRED",
            "evidence_links": [{"evidence_id": evidence["id"], "support_type": "SUPPORTS"}],
        },
    ).json()
    client.patch(
        f'/api/v1/insights/{insight["id"]}',
        headers={"If-Match": str(insight["revision"])},
        json={"statement": "Once."},
    )
    stale = client.patch(
        f'/api/v1/insights/{insight["id"]}',
        headers={"If-Match": str(insight["revision"])},
        json={"statement": "Stale write."},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"

    current = client.get(f'/api/v1/insights/{insight["id"]}/provenance').json()
    assert current["statement"] == "Once."
