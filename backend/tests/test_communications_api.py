"""Communication studio API tests (synthetic data only)."""
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.communications import get_llm_provider
from app.domains.communication.schemas import CommunicationDraft
from app.providers.contracts import LLMResult, LLMUsage, ProviderError, ProviderErrorCode
from app.main import app
from tests.conftest import requires_db

pytestmark = requires_db


class FakeProvider:
    model_name = "fake-model"

    async def generate_structured(self, *, output_schema, **kwargs):
        return LLMResult(
            data=output_schema(
                subject="Re: ANC earbuds RFQ",
                body="Dear Partner,\n\nThank you for your inquiry. Please confirm the delivery date.\n\nBest regards",
                key_points=["确认交期", "确认认证范围"],
                unconfirmed_items=["目标价格", "CE 证书型号覆盖"],
            ),
            provider="fake",
            model="fake-model",
            usage=LLMUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            latency_ms=3,
            finish_reason="stop",
            raw_content="{}",
        )


class FailProvider:
    model_name = "fail-model"

    async def generate_structured(self, **kwargs):
        raise ProviderError(ProviderErrorCode.UNAVAILABLE, "provider is down")


def create_inquiry(client: TestClient):
    response = client.post(
        "/api/v1/inquiries",
        json={
            "subject": "Communication test",
            "raw_text": "Synthetic RFQ: 1,000 ANC wireless earbuds for the German market.",
            "source_type": "TEXT",
        },
    )
    assert response.status_code == 201
    return response.json()


def create_communication(client: TestClient, inquiry_id):
    response = client.post(f'/api/v1/inquiries/{inquiry_id}/communications', json={"purpose": "澄清需求并推进报价"})
    assert response.status_code == 201
    return response.json()


def test_communication_target_is_idempotent_per_inquiry(client):
    inquiry = create_inquiry(client)
    first = create_communication(client, inquiry["id"])
    second = client.post(f'/api/v1/inquiries/{inquiry["id"]}/communications', json={})
    assert second.status_code == 201
    assert second.json()["id"] == first["id"]
    listed = client.get(f'/api/v1/inquiries/{inquiry["id"]}/communications')
    assert [item["id"] for item in listed.json()["items"]] == [first["id"]]


def test_generate_uses_provider_and_does_not_persist_a_fake_version(client, monkeypatch):
    inquiry = create_inquiry(client)
    communication = create_communication(client, inquiry["id"])
    app.dependency_overrides[get_llm_provider] = lambda: FakeProvider()
    try:
        generated = client.post(
            f'/api/v1/communications/{communication["id"]}/generate',
            json={"language": "中文", "tone": "Formal Business"},
        )
        assert generated.status_code == 200
        draft = generated.json()
        assert draft["provider"] == "fake"
        assert draft["model"] == "fake-model"
        assert "交期" in draft["body"] or "delivery" in draft["body"]
        assert draft["unconfirmed_items"]

        versions = client.get(f'/api/v1/communications/{communication["id"]}/versions')
        assert versions.status_code == 200
        assert versions.json()["items"] == []
    finally:
        app.dependency_overrides.clear()


def test_provider_failure_is_isolated_and_keeps_existing_versions(client):
    inquiry = create_inquiry(client)
    communication = create_communication(client, inquiry["id"])
    saved = client.post(
        f'/api/v1/communications/{communication["id"]}/versions',
        json={"language": "中文", "tone": "Formal Business", "body": "手工正文"},
    )
    assert saved.status_code == 201

    app.dependency_overrides[get_llm_provider] = lambda: FailProvider()
    try:
        failed = client.post(
            f'/api/v1/communications/{communication["id"]}/generate',
            json={"language": "中文", "tone": "Formal Business"},
        )
        assert failed.status_code == 503
        assert failed.json()["error"]["code"] == "PROVIDER_UNAVAILABLE"
    finally:
        app.dependency_overrides.clear()

    versions = client.get(f'/api/v1/communications/{communication["id"]}/versions')
    assert len(versions.json()["items"]) == 1


def test_saved_versions_are_immutable_and_restorable(client):
    inquiry = create_inquiry(client)
    communication = create_communication(client, inquiry["id"])

    first = client.post(
        f'/api/v1/communications/{communication["id"]}/versions',
        json={"language": "中文", "tone": "Formal Business", "body": "第一版正文", "origin": "AI"},
    ).json()
    second = client.post(
        f'/api/v1/communications/{communication["id"]}/versions',
        json={
            "language": "English",
            "tone": "Concise Direct",
            "body": "Second version",
            "based_on_version_id": first["id"],
        },
    ).json()
    assert [first["version_number"], second["version_number"]] == [1, 2]
    assert second["based_on_version_id"] == first["id"]

    current = client.get(f'/api/v1/communications/{communication["id"]}')
    assert current.json()["current_version"]["id"] == second["id"]
    assert current.json()["status"] == "SAVED"

    restored = client.post(f'/api/v1/communications/{communication["id"]}/versions/{first["id"]}/restore')
    assert restored.status_code == 200
    assert restored.json()["body"] == "第一版正文"

    saved_restore = client.post(
        f'/api/v1/communications/{communication["id"]}/versions',
        json={
            "language": "中文",
            "tone": "Formal Business",
            "body": "第一版正文（恢复）",
            "based_on_version_id": first["id"],
        },
    )
    assert saved_restore.status_code == 201
    assert saved_restore.json()["version_number"] == 3
    assert saved_restore.json()["based_on_version_id"] == first["id"]

    listed = client.get(f'/api/v1/communications/{communication["id"]}/versions')
    assert [item["version_number"] for item in listed.json()["items"]] == [3, 2, 1]
    # The original first version is unchanged.
    assert listed.json()["items"][2]["body"] == "第一版正文"


def test_restore_rejects_foreign_version(client):
    inquiry = create_inquiry(client)
    first = create_communication(client, inquiry["id"])
    second_inquiry = create_inquiry(client)
    second = create_communication(client, second_inquiry["id"])
    version = client.post(
        f'/api/v1/communications/{first["id"]}/versions',
        json={"language": "中文", "tone": "Formal Business", "body": "正文"},
    ).json()
    response = client.post(f'/api/v1/communications/{second["id"]}/versions/{version["id"]}/restore')
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "VERSION_NOT_FOUND"


def test_confirm_and_revoke_require_revision_and_keep_versions(client):
    inquiry = create_inquiry(client)
    communication = create_communication(client, inquiry["id"])
    revision = communication["revision"]

    missing = client.post(f'/api/v1/communications/{communication["id"]}/confirm')
    assert missing.status_code == 428

    conflict = client.post(
        f'/api/v1/communications/{communication["id"]}/confirm',
        headers={"If-Match": "99"},
    )
    assert conflict.status_code == 409

    confirmed = client.post(
        f'/api/v1/communications/{communication["id"]}/confirm',
        headers={"If-Match": str(revision)},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "FINAL_CONFIRMED"

    revoked = client.post(
        f'/api/v1/communications/{communication["id"]}/revoke',
        headers={"If-Match": str(confirmed.json()["revision"])},
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "SAVED"


def test_unknown_communication_returns_404(client):
    response = client.get(f'/api/v1/communications/{uuid4()}')
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "COMMUNICATION_NOT_FOUND"
