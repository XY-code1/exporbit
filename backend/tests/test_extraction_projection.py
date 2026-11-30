"""V2 抽取 → 持久化字段视图的投影与人工编辑保护测试。

无需数据库。这些用例的作用是让"人工编辑保护"可被证伪：
若投影或归并被绕过，相关断言必须失败。
"""
import pytest

from app.domains.extraction.projection import (
    ORIGIN_AI,
    ORIGIN_HUMAN,
    apply_extraction_to_fields,
    is_human_owned,
    merge_persisted_fields,
    project_v2_to_fields,
)
from app.domains.extraction.schemas import FIELD_ORDER
from app.domains.extraction.v2_schemas import StructuredInquiryExtraction
from tests.test_extraction_v2_schema import valid_payload


def _extraction(**overrides) -> StructuredInquiryExtraction:
    payload = valid_payload()
    payload.update(overrides)
    return StructuredInquiryExtraction.model_validate(payload)


# --- 投影 ---------------------------------------------------------------


def test_projection_covers_every_persisted_field():
    fields = project_v2_to_fields(_extraction())
    assert set(fields) == set(FIELD_ORDER)
    for name, field in fields.items():
        assert set(field) == {"value", "status", "origin", "evidence"}, name
        assert field["origin"] == ORIGIN_AI, name


def test_projection_marks_every_field_as_ai_owned():
    # AI 自己的输出绝不能被标成 HUMAN，否则后续重跑会被永久锁死。
    fields = project_v2_to_fields(_extraction())
    assert all(field["origin"] == ORIGIN_AI for field in fields.values())


def test_projection_merges_quantity_and_unit():
    extraction = _extraction()
    product = extraction.products[0]
    product.quantity.value = 1000.0
    product.quantity_unit.value = "pcs"
    assert project_v2_to_fields(extraction)["quantity"]["value"] == "1000 pcs"


def test_projection_renders_integral_quantity_without_decimals():
    extraction = _extraction()
    extraction.products[0].quantity.value = 500.0
    extraction.products[0].quantity_unit.value = "套"
    assert project_v2_to_fields(extraction)["quantity"]["value"] == "500 套"


def test_projection_keeps_quantity_without_unit():
    extraction = _extraction()
    extraction.products[0].quantity.value = 250.0
    extraction.products[0].quantity_unit.value = None
    assert project_v2_to_fields(extraction)["quantity"]["value"] == "250"


def test_missing_quantity_becomes_insufficient_data():
    extraction = _extraction()
    extraction.products[0].quantity.value = None
    field = project_v2_to_fields(extraction)["quantity"]
    assert field["value"] is None
    assert field["status"] == "INSUFFICIENT_DATA"
    assert field["evidence"] is None


def test_customization_list_is_joined():
    extraction = _extraction()
    extraction.products[0].customization_requirements.value = ["Logo 丝印", "彩盒包装"]
    assert project_v2_to_fields(extraction)["customization_needs"]["value"] == "Logo 丝印、彩盒包装"


def test_empty_list_is_treated_as_missing_not_empty_string():
    extraction = _extraction()
    extraction.products[0].customization_requirements.value = []
    field = project_v2_to_fields(extraction)["customization_needs"]
    assert field["value"] is None
    assert field["status"] == "INSUFFICIENT_DATA"


def test_customer_need_falls_back_to_description():
    extraction = _extraction()
    extraction.products[0].product_type.value = None
    extraction.products[0].product_description.value = "无线降噪耳机"
    assert project_v2_to_fields(extraction)["customer_need"]["value"] == "无线降噪耳机"


def test_value_present_but_marked_absent_is_downgraded_not_confirmed():
    # 自相矛盾的模型输出不得被当作已确认事实。
    # 经由 model_validate 构造，与真实 provider 返回路径一致。
    payload = valid_payload()
    payload["products"][0]["product_type"] = {
        "value": "耳机", "status": "INSUFFICIENT_DATA", "evidence": "耳机",
    }
    extraction = StructuredInquiryExtraction.model_validate(payload)
    assert project_v2_to_fields(extraction)["customer_need"]["status"] == "NEEDS_CONFIRMATION"


# --- 人工编辑保护 -------------------------------------------------------


def test_human_owned_field_is_never_overwritten():
    existing = {
        "quantity": {"value": "800 套", "status": "CONFIRMED", "origin": ORIGIN_HUMAN, "evidence": "人工核实"},
    }
    merged, _ = apply_extraction_to_fields(existing, _extraction())
    assert merged["quantity"]["value"] == "800 套"
    assert merged["quantity"]["origin"] == ORIGIN_HUMAN


def test_human_owned_field_survives_many_reruns():
    existing = {
        "target_market": {"value": "波兰", "status": "CONFIRMED", "origin": ORIGIN_HUMAN, "evidence": None},
    }
    for _ in range(5):
        existing, _ = apply_extraction_to_fields(existing, _extraction())
    assert existing["target_market"]["value"] == "波兰"
    assert existing["target_market"]["origin"] == ORIGIN_HUMAN


def test_ai_owned_field_is_refreshed_on_rerun():
    existing = {
        "target_market": {"value": "旧市场", "status": "NEEDS_CONFIRMATION", "origin": ORIGIN_AI, "evidence": None},
    }
    merged, changed = apply_extraction_to_fields(existing, _extraction())
    assert changed is True
    assert merged["target_market"]["value"] != "旧市场"


def test_ai_confirmed_field_is_still_refreshable():
    # 关键区别：保护依据 origin，而非 status。AI 标记为 CONFIRMED 的字段
    # 仍归 AI 所有，否则首轮抽取即把字段永久冻结。
    existing = {
        "target_market": {"value": "旧市场", "status": "CONFIRMED", "origin": ORIGIN_AI, "evidence": None},
    }
    merged, changed = apply_extraction_to_fields(existing, _extraction())
    assert changed is True
    assert merged["target_market"]["value"] != "旧市场"


def test_missing_fields_are_filled_from_empty_state():
    merged, changed = apply_extraction_to_fields({}, _extraction())
    assert changed is True
    assert set(merged) == set(FIELD_ORDER)


def test_identical_proposal_reports_no_change():
    first, _ = apply_extraction_to_fields({}, _extraction())
    second, changed = apply_extraction_to_fields(first, _extraction())
    assert changed is False
    assert second == first


def test_unknown_persisted_keys_are_preserved():
    existing = {"custom_note": "人工备注", "legacy_field": {"value": "x"}}
    merged, _ = apply_extraction_to_fields(existing, _extraction())
    assert merged["custom_note"] == "人工备注"
    assert merged["legacy_field"] == {"value": "x"}


def test_human_field_without_value_does_not_block_ai_fill():
    # 人工清空的字段不应永久阻塞 AI 补全。
    existing = {
        "quantity": {"value": None, "status": "INSUFFICIENT_DATA", "origin": ORIGIN_HUMAN, "evidence": None},
    }
    merged, _ = apply_extraction_to_fields(existing, _extraction())
    assert merged["quantity"]["origin"] == ORIGIN_AI


@pytest.mark.parametrize(
    "current,expected",
    [
        ({"value": "x", "origin": ORIGIN_HUMAN}, True),
        ({"value": "x", "origin": ORIGIN_AI}, False),
        ({"value": None, "origin": ORIGIN_HUMAN}, False),
        ({"value": "x"}, False),
        (None, False),
        ("not-a-dict", False),
    ],
)
def test_is_human_owned_cases(current, expected):
    assert is_human_owned(current) is expected


def test_non_dict_existing_state_is_tolerated():
    merged, changed = merge_persisted_fields(None, project_v2_to_fields(_extraction()))
    assert changed is True
    assert set(merged) == set(FIELD_ORDER)
