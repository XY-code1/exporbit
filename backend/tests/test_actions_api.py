"""Business action API tests (synthetic data only)."""
from tests.conftest import TestingSession, requires_db

from app.domains.audit.models import AuditLog

pytestmark = requires_db


def create_inquiry(client, subject="Action test"):
    response = client.post(
        "/api/v1/inquiries",
        json={
            "subject": subject,
            "raw_text": "Synthetic RFQ: 500 wireless earbuds for the German market.",
            "source_type": "TEXT",
        },
    )
    assert response.status_code == 201
    return response.json()


def create_insight(client, inquiry_id, statement="回复时应说明 CE 文件并确认包装回收标识（合成）"):
    evidence = client.post(
        f"/api/v1/inquiries/{inquiry_id}/evidence",
        json={
            "kind": "MANUAL",
            "title": "客户邮件摘要（手工导入，合成）",
            "content": "客户要求包装印回收标识，并询问 CE 文件。合成测试内容。",
            "source_category": "CUSTOMER_INQUIRY",
            "captured_by": "tester",
        },
    ).json()["evidence"]
    created = client.post(
        f"/api/v1/inquiries/{inquiry_id}/insights",
        json={
            "statement": statement,
            "status": "INFERRED",
            "evidence_links": [{"evidence_id": evidence["id"], "support_type": "SUPPORTS"}],
        },
    )
    assert created.status_code == 201, created.text
    return created.json()


def create_action(client, inquiry_id, insight_id, **overrides):
    payload = {
        "insight_id": insight_id,
        "title": "向客户确认 CE 型号覆盖范围",
        "rationale": "客户已询问 CE 文件，需先确认覆盖型号。",
        "priority": "HIGH",
        "action_object": "CUSTOMER_INQUIRY",
    }
    payload.update(overrides)
    return client.post(f"/api/v1/inquiries/{inquiry_id}/actions", json=payload)


def test_action_requires_an_insight_of_the_same_inquiry(client):
    first = create_inquiry(client, "Action owner 1")
    second = create_inquiry(client, "Action owner 2")
    insight = create_insight(client, first["id"])

    ok = create_action(client, first["id"], insight["id"])
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert body["status"] == "PENDING"
    assert body["origin"] == "AI"
    assert body["insight"]["id"] == insight["id"]
    assert body["confirmed_at"] is None

    cross = create_action(client, second["id"], insight["id"])
    assert cross.status_code == 409
    assert cross.json()["error"]["code"] == "INSIGHT_INQUIRY_MISMATCH"


def test_action_confirmation_sets_owner_and_revision(client):
    inquiry = create_inquiry(client)
    insight = create_insight(client, inquiry["id"])
    action = create_action(client, inquiry["id"], insight["id"]).json()

    confirmed = client.patch(
        f"/api/v1/actions/{action['id']}",
        json={"status": "CONFIRMED"},
        headers={"If-Match": str(action["revision"])},
    )
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()
    assert body["status"] == "CONFIRMED"
    assert body["revision"] == 2
    assert body["confirmed_at"] is not None
    assert body["owner_id"] is not None


def test_action_revision_guard(client):
    inquiry = create_inquiry(client)
    insight = create_insight(client, inquiry["id"])
    action = create_action(client, inquiry["id"], insight["id"]).json()

    missing = client.patch(f"/api/v1/actions/{action['id']}", json={"status": "CONFIRMED"})
    assert missing.status_code == 428

    stale = client.patch(
        f"/api/v1/actions/{action['id']}",
        json={"status": "CONFIRMED"},
        headers={"If-Match": "99"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"


def test_invalid_status_transition_is_rejected(client):
    inquiry = create_inquiry(client)
    insight = create_insight(client, inquiry["id"])
    action = create_action(client, inquiry["id"], insight["id"]).json()
    confirmed = client.patch(
        f"/api/v1/actions/{action['id']}",
        json={"status": "CONFIRMED"},
        headers={"If-Match": str(action["revision"])},
    ).json()

    # CONFIRMED -> PENDING is not part of the Spec G.5 lifecycle.
    rejected = client.patch(
        f"/api/v1/actions/{action['id']}",
        json={"status": "PENDING"},
        headers={"If-Match": str(confirmed["revision"])},
    )
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "ACTION_STATUS_INVALID"


def test_action_creation_is_audited(client):
    inquiry = create_inquiry(client)
    insight = create_insight(client, inquiry["id"])
    action = create_action(client, inquiry["id"], insight["id"]).json()

    with TestingSession() as session:
        rows = [
            row
            for row in session.query(AuditLog).all()
            if row.entity_type == "business_action" and str(row.entity_id) == action["id"]
        ]
    assert [row.action for row in rows] == ["ACTION_CREATED"]
    assert rows[0].after_json["insight_id"] == insight["id"]
    assert rows[0].actor_type == "HUMAN"


def test_list_actions_is_scoped_to_the_inquiry(client):
    first = create_inquiry(client, "List 1")
    second = create_inquiry(client, "List 2")
    insight = create_insight(client, first["id"])
    create_action(client, first["id"], insight["id"])
    create_action(client, first["id"], insight["id"], title="第二条建议")

    listed = client.get(f"/api/v1/inquiries/{first['id']}/actions")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 2
    assert client.get(f"/api/v1/inquiries/{second['id']}/actions").json()["items"] == []
