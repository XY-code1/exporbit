"""产品资料维护（MVP）：建档、修改、删除、CSV 导入、回复引用。"""
from tests.conftest import TestingSession, requires_db

from app.domains.audit.models import AuditLog

pytestmark = requires_db


def _create(client, **overrides):
    payload = {"sku": "TP-TEST-1", "name": "测试 ANC 耳机", "moq": 500, "is_demo": False}
    payload.update(overrides)
    response = client.post("/api/v1/products", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _inquiry(client, subject="Product profile test"):
    return client.post(
        "/api/v1/inquiries",
        json={"subject": subject, "raw_text": "We need 1000 ANC earbuds for Germany."},
    ).json()


def test_product_profile_can_be_created_updated_and_deleted(client):
    created = _create(client, capabilities={"oem_odm": True, "certifications": ["CE"]})

    updated = client.put(
        f"/api/v1/products/{created['id']}",
        json={"name": "测试 ANC 耳机（升级）", "moq": 1000},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["name"] == "测试 ANC 耳机（升级）"
    assert body["moq"] == 1000
    assert body["revision"] == 2

    assert client.delete(f"/api/v1/products/{created['id']}").status_code == 204
    skus = [item["sku"] for item in client.get("/api/v1/products").json()["items"]]
    assert "TP-TEST-1" not in skus


def test_csv_import_creates_and_skips_without_overwriting(client):
    existing = _create(client, sku="TP-DUP", name="已有产品")

    csv_text = "\n".join([
        "sku,name,category,moq,specifications,oem_odm,customization,certifications,delivery,is_demo",
        "TP-NEW,CSV 导入耳机,消费电子,300,驱动单元:10mm;续航:6小时,true,Logo 丝印,CE;RoHS,30 天,false",
        "TP-DUP,不应覆盖,消费电子,1,,,,,,,",
        ",缺少 SKU,消费电子,,,,,,,",
    ])
    response = client.post("/api/v1/products/import", json={"csv": csv_text})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["created"] == 1
    assert result["skipped"] == ["TP-DUP"]
    assert len(result["errors"]) == 1

    items = {item["sku"]: item for item in client.get("/api/v1/products").json()["items"]}
    assert items["TP-NEW"]["specifications"] == {"驱动单元": "10mm", "续航": "6小时"}
    assert items["TP-NEW"]["capabilities"]["certifications"] == ["CE", "RoHS"]
    # 已存在的人工资料不得被 CSV 覆盖
    assert items["TP-DUP"]["id"] == existing["id"]
    assert items["TP-DUP"]["name"] == "已有产品"


def test_product_changes_are_audited(client):
    created = _create(client)
    client.put(f"/api/v1/products/{created['id']}", json={"moq": 800})
    client.delete(f"/api/v1/products/{created['id']}")

    with TestingSession() as session:
        actions = [
            row.action
            for row in session.query(AuditLog).all()
            if row.entity_type == "product" and str(row.entity_id) == created["id"]
        ]
    assert actions == ["PRODUCT_CREATED", "PRODUCT_UPDATED", "PRODUCT_DELETED"]


def test_reply_context_includes_matched_product_profiles(client):
    from app.application.communication_service import _build_context
    from app.domains.inquiry.models import Inquiry

    inquiry = _inquiry(client)
    product = _create(
        client,
        sku="TP-CTX",
        name="上下文耳机",
        moq=500,
        specifications={"降噪": "ANC"},
        capabilities={"oem_odm": True, "certifications": ["CE"], "delivery": "30 天"},
    )
    client.post(f"/api/v1/inquiries/{inquiry['id']}/product-matches", json={"product_id": product["id"]})

    with TestingSession() as session:
        context = _build_context(session, session.get(Inquiry, inquiry["id"]), [], [])

    assert "TP-CTX" in context
    assert "上下文耳机" in context
    assert "认证：CE" in context
    assert "交期：30 天" in context
