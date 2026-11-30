"""Product catalog and product-match API tests (synthetic data only)."""
from uuid import uuid4

from tests.conftest import TestingSession, requires_db

from app.domains.extraction.models import InquiryExtractionRecord

pytestmark = requires_db


def create_inquiry(client, subject="Product match test"):
    response = client.post(
        "/api/v1/inquiries",
        json={
            "subject": subject,
            "raw_text": "Synthetic RFQ: 1,000 ANC wireless earbuds with OEM logo for Germany.",
            "source_type": "TEXT",
        },
    )
    assert response.status_code == 201
    return response.json()


def add_extraction(inquiry_id, *, quantity=1000, customization=None, certifications=None):
    structured = {
        "customer": {
            "customer_name": {"value": "Buyer", "status": "CONFIRMED"},
            "company_name": {"value": "Nordlicht GmbH", "status": "CONFIRMED"},
            "email": {"value": None, "status": "INSUFFICIENT_DATA"},
            "country": {"value": "DE", "status": "CONFIRMED"},
        },
        "products": [
            {
                "product_type": {"value": "ANC 无线耳机", "status": "CONFIRMED"},
                "product_description": {"value": "TWS earbuds", "status": "CONFIRMED"},
                "quantity": {"value": quantity, "status": "CONFIRMED"},
                "quantity_unit": {"value": "台", "status": "CONFIRMED"},
                "specifications": {"value": {"降噪": "ANC"}, "status": "CONFIRMED"},
                "customization_requirements": {"value": customization or [], "status": "CONFIRMED"},
                "certification_requirements": {"value": certifications or [], "status": "CONFIRMED"},
            }
        ],
        "business": {
            "target_market": {"value": "德国", "status": "CONFIRMED"},
            "expected_delivery": {"value": "2026-12-31 前", "status": "NEEDS_CONFIRMATION"},
            "target_price": {"value": None, "status": "INSUFFICIENT_DATA"},
            "purchasing_intent": {"value": "OEM 采购", "status": "CONFIRMED"},
        },
        "missing_fields": ["target_price"],
        "clarification_questions": ["目标价格是多少？"],
    }
    with TestingSession() as session:
        session.add(
            InquiryExtractionRecord(
                inquiry_id=inquiry_id,
                status="SUCCESS",
                provider_code="deepseek",
                model="test-model",
                structured_data=structured,
            )
        )
        session.commit()


def test_products_are_seeded_once_and_labelled_as_demo(client):
    first = client.get("/api/v1/products")
    second = client.get("/api/v1/products")
    assert first.status_code == second.status_code == 200
    skus = [item["sku"] for item in first.json()["items"]]
    assert skus == ["TP-E100", "TP-E200"] == [item["sku"] for item in second.json()["items"]]
    assert all(item["is_demo"] is True for item in first.json()["items"])


def test_match_without_extraction_stays_unknown_and_does_not_invent_values(client):
    inquiry = create_inquiry(client)
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches',
        json={"sku": "TP-E100"},
    )
    assert response.status_code == 201
    match = response.json()
    assert match["overall_status"] == "UNKNOWN"
    assert match["origin"] == "AI"
    assert set(match["dimension_results"]) == {"specifications", "moq", "oem_odm", "delivery", "certification"}
    assert all(entry["status"] == "UNKNOWN" for entry in match["dimension_results"].values())


def test_match_uses_latest_extraction_and_only_marks_explicit_comparisons(client):
    inquiry = create_inquiry(client)
    add_extraction(inquiry["id"], quantity=1000, customization=["Logo 丝印"], certifications=["CE"])
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches',
        json={"sku": "TP-E100"},
    )
    assert response.status_code == 201
    dimensions = response.json()["dimension_results"]
    assert dimensions["moq"]["status"] == "MATCH"
    assert dimensions["oem_odm"]["status"] == "MATCH"
    assert dimensions["certification"]["status"] == "UNKNOWN"
    assert "型号覆盖" in dimensions["certification"]["rationale"]
    assert dimensions["delivery"]["status"] == "UNKNOWN"
    # specifications share the 降噪 key, so all requested keys are present.
    assert dimensions["specifications"]["status"] == "MATCH"
    assert response.json()["overall_status"] == "UNKNOWN"


def test_low_quantity_is_a_mismatch_not_an_unknown(client):
    inquiry = create_inquiry(client)
    add_extraction(inquiry["id"], quantity=300)
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches',
        json={"sku": "TP-E100"},
    ).json()
    assert match["dimension_results"]["moq"]["status"] == "MISMATCH"
    assert match["overall_status"] == "MISMATCH"


def test_human_dimension_edit_is_versioned_and_protected(client):
    inquiry = create_inquiry(client)
    add_extraction(inquiry["id"], quantity=1000, customization=["Logo 丝印"], certifications=["CE"])
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches',
        json={"sku": "TP-E100"},
    ).json()

    missing_header = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}',
        json={"dimension": "certification", "status": "MATCH", "note": "已核对证书型号覆盖"},
    )
    assert missing_header.status_code == 428

    conflict = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}',
        headers={"If-Match": "99"},
        json={"dimension": "certification", "status": "MATCH", "note": "已核对证书型号覆盖"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "REVISION_CONFLICT"

    updated = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}',
        headers={"If-Match": str(match["revision"])},
        json={"dimension": "certification", "status": "MATCH", "note": "已核对证书型号覆盖"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["revision"] == match["revision"] + 1
    assert body["origin"] == "HUMAN"
    assert body["dimension_results"]["certification"]["status"] == "MATCH"
    assert body["dimension_results"]["certification"]["origin"] == "HUMAN"
    assert body["dimension_results"]["certification"]["rationale"] == "已核对证书型号覆盖"
    # delivery is still UNKNOWN, so the overall result cannot be MATCH.
    assert body["overall_status"] == "UNKNOWN"

    closed = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}',
        headers={"If-Match": str(body["revision"])},
        json={"dimension": "delivery", "status": "MATCH", "note": "交期已与客户确认"},
    )
    assert closed.status_code == 200
    assert closed.json()["overall_status"] == "MATCH"


def test_invalid_dimension_and_duplicate_candidate_are_rejected(client):
    inquiry = create_inquiry(client)
    match = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches',
        json={"sku": "TP-E100"},
    ).json()
    invalid = client.patch(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches/{match["id"]}',
        headers={"If-Match": str(match["revision"])},
        json={"dimension": "price", "status": "MATCH"},
    )
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "DIMENSION_INVALID"

    duplicate = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches',
        json={"product_id": match["product"]["id"]},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "MATCH_EXISTS"


def test_cross_inquiry_match_update_and_delete_are_scoped(client):
    first = create_inquiry(client, "First")
    second = create_inquiry(client, "Second")
    match = client.post(
        f'/api/v1/inquiries/{first["id"]}/product-matches',
        json={"sku": "TP-E100"},
    ).json()

    wrong_inquiry = client.patch(
        f'/api/v1/inquiries/{second["id"]}/product-matches/{match["id"]}',
        headers={"If-Match": str(match["revision"])},
        json={"is_primary": True},
    )
    assert wrong_inquiry.status_code == 404

    removed = client.delete(f'/api/v1/inquiries/{first["id"]}/product-matches/{match["id"]}')
    assert removed.status_code == 204
    assert client.get(f'/api/v1/inquiries/{first["id"]}/product-matches').json()["items"] == []


def test_product_creation_rejects_duplicate_sku(client):
    created = client.post(
        "/api/v1/products",
        json={"sku": "TP-NEW", "name": "新档案", "moq": 200, "is_demo": True},
    )
    assert created.status_code == 201
    duplicate = client.post(
        "/api/v1/products",
        json={"sku": "TP-NEW", "name": "重复 SKU"},
    )
    assert duplicate.status_code == 409


def test_unknown_inquiry_and_product_return_404(client):
    missing = client.get(f'/api/v1/inquiries/{uuid4()}/product-matches')
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "INQUIRY_NOT_FOUND"

    inquiry = create_inquiry(client)
    unknown_product = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/product-matches',
        json={"sku": "DOES-NOT-EXIST"},
    )
    assert unknown_product.status_code == 404
    assert unknown_product.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
