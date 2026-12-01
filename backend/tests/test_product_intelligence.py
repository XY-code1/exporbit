"""Cross-inquiry product intelligence tests (synthetic data only)."""
from uuid import uuid4

from tests.conftest import TestingSession, requires_db

from app.domains.extraction.models import InquiryExtractionRecord

pytestmark = requires_db


def create_inquiry(client, subject="Intelligence test"):
    response = client.post(
        "/api/v1/inquiries",
        json={
            "subject": subject,
            "raw_text": "Synthetic RFQ for cross-inquiry product intelligence.",
            "source_type": "TEXT",
        },
    )
    assert response.status_code == 201
    return response.json()


def add_extraction(inquiry_id, *, products=None, market=("德国", "CONFIRMED")):
    if products is None:
        products = [
            {
                "product_type": {"value": "ANC 无线耳机", "status": "CONFIRMED"},
                "product_description": {"value": "TWS earbuds", "status": "CONFIRMED"},
                "quantity": {"value": 100, "status": "CONFIRMED"},
                "quantity_unit": {"value": "台", "status": "CONFIRMED"},
                "specifications": {"value": {"降噪": "ANC"}, "status": "CONFIRMED"},
                "customization_requirements": {"value": [], "status": "CONFIRMED"},
                "certification_requirements": {"value": ["CE"], "status": "CONFIRMED"},
            }
        ]
    structured = {
        "customer": {
            "customer_name": {"value": "Buyer", "status": "CONFIRMED"},
            "company_name": {"value": "Nordlicht GmbH", "status": "CONFIRMED"},
            "email": {"value": None, "status": "INSUFFICIENT_DATA"},
            "country": {"value": "DE", "status": "CONFIRMED"},
        },
        "products": products,
        "business": {
            "target_market": {"value": market[0], "status": market[1]},
            "expected_delivery": {"value": None, "status": "INSUFFICIENT_DATA"},
            "target_price": {"value": None, "status": "INSUFFICIENT_DATA"},
            "purchasing_intent": {"value": "OEM 采购", "status": "CONFIRMED"},
        },
        "missing_fields": [],
        "clarification_questions": [],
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


def match_product(client, inquiry_id, sku):
    response = client.post(
        f"/api/v1/inquiries/{inquiry_id}/product-matches",
        json={"sku": sku},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_summary_reports_seeded_products_with_zero_demand(client):
    response = client.get("/api/v1/product-intelligence/summary")
    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["sku"] for item in items] == ["TP-E100", "TP-E200"]
    assert all(item["inquiry_count"] == 0 for item in items)
    assert all(item["is_demo"] for item in items)
    assert all(item["focus_dimensions"] == [] for item in items)


def test_summary_counts_inquiries_and_dimension_gaps(client):
    first = create_inquiry(client, "Gap test 1")
    second = create_inquiry(client, "Gap test 2")
    add_extraction(first["id"])
    add_extraction(second["id"])
    # quantity 100 is below TP-E100's MOQ 500, so the moq dimension mismatches.
    match_product(client, first["id"], "TP-E100")
    match_product(client, second["id"], "TP-E100")

    items = client.get("/api/v1/product-intelligence/summary").json()["items"]
    e100 = next(item for item in items if item["sku"] == "TP-E100")
    assert e100["inquiry_count"] == 2
    assert e100["match_status_counts"] == {"MATCH": 0, "MISMATCH": 2, "UNKNOWN": 0}
    assert e100["dimension_gaps"]["moq"]["mismatch"] == 2
    assert "moq" in e100["focus_dimensions"]


def test_summary_counts_statuses_and_confirmations(client):
    inquiry = create_inquiry(client)
    add_extraction(inquiry["id"], products=[
        {
            "product_type": {"value": "ANC 无线耳机", "status": "CONFIRMED"},
            "product_description": {"value": "TWS", "status": "CONFIRMED"},
            "quantity": {"value": 1000, "status": "CONFIRMED"},
            "quantity_unit": {"value": "台", "status": "CONFIRMED"},
            "specifications": {"value": {"降噪": "ANC"}, "status": "CONFIRMED"},
            "customization_requirements": {"value": [], "status": "CONFIRMED"},
            "certification_requirements": {"value": ["CE"], "status": "CONFIRMED"},
        }
    ])
    matched = match_product(client, inquiry["id"], "TP-E200")
    client.patch(
        f"/api/v1/inquiries/{inquiry['id']}/product-matches/{matched['id']}",
        json={"confirmation": "CONFIRMED"},
        headers={"If-Match": str(matched["revision"])},
    )

    items = client.get("/api/v1/product-intelligence/summary").json()["items"]
    e200 = next(item for item in items if item["sku"] == "TP-E200")
    assert e200["inquiry_count"] == 1
    assert e200["confirmation_counts"]["CONFIRMED"] == 1
    assert e200["primary_count"] == 0


def test_demand_themes_aggregate_across_inquiries_and_all_requirements(client):
    first = create_inquiry(client, "Theme test 1")
    add_extraction(
        first["id"],
        products=[
            {
                "product_type": {"value": "ANC 无线耳机", "status": "CONFIRMED"},
                "product_description": {"value": "TWS", "status": "CONFIRMED"},
                "quantity": {"value": 100, "status": "CONFIRMED"},
                "quantity_unit": {"value": "台", "status": "CONFIRMED"},
                "specifications": {"value": {"降噪": "ANC"}, "status": "CONFIRMED"},
                "customization_requirements": {"value": ["Logo 丝印"], "status": "CONFIRMED"},
                "certification_requirements": {"value": ["CE"], "status": "CONFIRMED"},
            },
            {
                "product_type": {"value": "充电盒", "status": "CONFIRMED"},
                "product_description": {"value": "Case", "status": "CONFIRMED"},
                "quantity": {"value": 100, "status": "CONFIRMED"},
                "quantity_unit": {"value": "台", "status": "CONFIRMED"},
                "specifications": {"value": {"续航": "8 小时"}, "status": "CONFIRMED"},
                "customization_requirements": {"value": [], "status": "CONFIRMED"},
                "certification_requirements": {"value": ["RoHS"], "status": "CONFIRMED"},
            },
        ],
    )

    second = create_inquiry(client, "Theme test 2")
    add_extraction(second["id"])

    themes = client.get("/api/v1/product-intelligence/demand-themes").json()
    assert themes["inquiry_count"] == 2
    assert themes["analyzed_inquiry_count"] == 2
    # the second product requirement of the first inquiry must be counted too
    assert themes["product_requirement_count"] == 3

    noise = {item["key"]: item for item in themes["specification_themes"]}
    assert noise["降噪"]["inquiry_count"] == 2
    assert noise["降噪"]["values"] == [{"value": "ANC", "inquiry_count": 2}]
    assert noise["续航"]["values"] == [{"value": "8 小时", "inquiry_count": 1}]

    assert {"value": "CE", "inquiry_count": 2} in themes["certification_requirements"]
    assert {"value": "RoHS", "inquiry_count": 1} in themes["certification_requirements"]
    assert {"value": "Logo 丝印", "inquiry_count": 1} in themes["customization_requirements"]
    assert themes["target_markets"] == [{"value": "德国", "inquiry_count": 2}]


def test_demand_themes_excludes_unconfirmed_values(client):
    inquiry = create_inquiry(client)
    add_extraction(
        inquiry["id"],
        products=[
            {
                "product_type": {"value": "ANC 无线耳机", "status": "CONFIRMED"},
                "product_description": {"value": "TWS", "status": "CONFIRMED"},
                "quantity": {"value": 100, "status": "CONFIRMED"},
                "quantity_unit": {"value": "台", "status": "CONFIRMED"},
                # unconfirmed specification -> must not become a theme
                "specifications": {"value": {"降噪": "ANC"}, "status": "NEEDS_CONFIRMATION"},
                "customization_requirements": {"value": [], "status": "CONFIRMED"},
                "certification_requirements": {"value": [], "status": "CONFIRMED"},
            }
        ],
        market=("德国", "NEEDS_CONFIRMATION"),
    )

    themes = client.get("/api/v1/product-intelligence/demand-themes").json()
    assert themes["analyzed_inquiry_count"] == 1
    assert themes["specification_themes"] == []
    assert themes["target_markets"] == []


def test_demand_themes_empty_without_extractions(client):
    create_inquiry(client)
    themes = client.get("/api/v1/product-intelligence/demand-themes").json()
    assert themes["inquiry_count"] == 1
    assert themes["analyzed_inquiry_count"] == 0
    assert themes["product_requirement_count"] == 0
