"""V2 抽取结果 → 询盘持久化字段视图的投影与归并。

为什么需要本模块：

1. `inquiry_extractions` 保存的是不可变的 V2 嵌套结果（customer/products/
   business），而 `inquiries.extracted_fields` 是 Snapshot 读取的扁平字段视图
   （`docs/DATA_MODEL_DESIGN.md:57`）。两者结构不同，需要一层显式投影。

2. `extraction/service.py:merge_extraction` 按 `status` 判断保护，但 AI 自己
   也会输出 `CONFIRMED`。若直接复用，AI 首次写入的字段会在重跑时被当成
   "受保护"而永远无法刷新。因此持久化字段额外记录 `origin`
   （`AI` / `HUMAN`），保护规则以 `origin` 为准：

   - `origin == "HUMAN"` 且有值 → 永不被 AI 覆盖（`AGENTS.md:20`）。
   - 其余字段归 AI 所有，重跑可刷新（`docs/DATA_MODEL_DESIGN.md:59`）。

   `merge_extraction` 与其既有测试保持原样，不在本次改动范围内。

3. 未知的历史键原样保留，不因投影丢失。
"""
from __future__ import annotations

from typing import Any

from app.domains.extraction.schemas import FIELD_ORDER
from app.domains.extraction.v2_schemas import StructuredInquiryExtraction

ORIGIN_AI = "AI"
ORIGIN_HUMAN = "HUMAN"

# 与 docs/INQUIRY_WORKSPACE_SPEC.md 一致：无值即视为缺失，不编造占位符。
_ABSENT_STATUSES = frozenset({"INSUFFICIENT_DATA", "UNAVAILABLE"})


def _field(value: Any, status: str, evidence: str | None = None) -> dict:
    """构造一个持久化字段。无值时状态统一归一为缺失，并丢弃证据。"""
    if value is None or (isinstance(value, (list, dict, str)) and len(value) == 0):
        return {"value": None, "status": "INSUFFICIENT_DATA", "origin": ORIGIN_AI, "evidence": None}
    if status in _ABSENT_STATUSES:
        # 有值却标记为缺失属于模型自相矛盾，按"待确认"处理，不冒充已确认。
        status = "NEEDS_CONFIRMATION"
    return {"value": value, "status": status, "origin": ORIGIN_AI, "evidence": evidence}


def _status_of(source) -> str:
    """取状态字符串。Enum 与裸字符串都接受，避免依赖赋值路径。"""
    status = source.status
    return status.value if hasattr(status, "value") else str(status)


def _from_status_value(source, *, transform=None) -> dict:
    """由 V2 `StatusValue` 生成持久化字段。"""
    raw = source.value
    if transform is not None and raw is not None:
        raw = transform(raw)
    return _field(raw, _status_of(source), source.evidence)


def _join(values: list[str] | None) -> str | None:
    if not values:
        return None
    return "、".join(str(item).strip() for item in values if str(item).strip()) or None


def _quantity(product) -> dict:
    """数量与单位合并为一个可读字段，单位缺失时只呈现数量。"""
    quantity = product.quantity
    if quantity.value is None:
        return _field(None, "INSUFFICIENT_DATA")
    amount = quantity.value
    # 1000.0 → "1000"，避免 Snapshot 出现无意义的小数位。
    rendered = str(int(amount)) if float(amount).is_integer() else str(amount)
    unit = (product.quantity_unit.value or "").strip()
    return _field(f"{rendered} {unit}".strip(), _status_of(quantity), quantity.evidence)


def project_v2_to_fields(extraction: StructuredInquiryExtraction) -> dict:
    """把 V2 抽取结果投影为扁平字段视图。

    产品维度取首个产品（`products` 的 `min_length=1` 已保证存在）。多产品的
    完整信息仍可从不可变的 `inquiry_extractions` 记录读取，本视图只服务
    Snapshot Level 1。
    """
    product = extraction.products[0]
    business = extraction.business

    customer_need = _from_status_value(product.product_type)
    if customer_need["value"] is None:
        # 产品类型缺失时退回到描述，避免 Snapshot 首要字段空白。
        customer_need = _from_status_value(product.product_description)

    return {
        "customer_need": customer_need,
        "quantity": _quantity(product),
        "target_market": _from_status_value(business.target_market),
        "customization_needs": _from_status_value(
            product.customization_requirements, transform=_join
        ),
        "delivery_timeline": _from_status_value(business.expected_delivery),
        "price_terms": _from_status_value(business.target_price),
    }


def is_human_owned(current: Any) -> bool:
    """字段是否由人工拥有，从而不可被 AI 覆盖。"""
    if not isinstance(current, dict):
        return False
    return current.get("origin") == ORIGIN_HUMAN and current.get("value") is not None


def merge_persisted_fields(existing: Any, proposal: dict) -> tuple[dict, bool]:
    """把 AI 提案并入已持久化字段，人工值优先。

    返回 `(merged, changed)`。人工拥有的字段原样保留；其余字段由 AI 提案刷新；
    未参与投影的历史键保持不变。
    """
    current_fields = existing if isinstance(existing, dict) else {}
    merged: dict = {}
    changed = False

    for name in FIELD_ORDER:
        current = current_fields.get(name)
        if is_human_owned(current):
            merged[name] = current
            continue
        candidate = proposal.get(name)
        if candidate is None:
            if current is not None:
                merged[name] = current
            continue
        if current != candidate:
            changed = True
        merged[name] = candidate

    for key, value in current_fields.items():
        if key not in merged:
            merged[key] = value

    return merged, changed


def apply_extraction_to_fields(
    existing: Any, extraction: StructuredInquiryExtraction
) -> tuple[dict, bool]:
    """投影 + 归并的组合入口，供抽取服务调用。"""
    return merge_persisted_fields(existing, project_v2_to_fields(extraction))
