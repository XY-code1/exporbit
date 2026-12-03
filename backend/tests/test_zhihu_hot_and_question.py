"""知乎热榜与社区求助草稿测试（全部离线）。"""
import json
import httpx
import pytest
from sqlalchemy import select

from app.application.zhihu_question_service import ZhihuQuestionService
from app.api.knowledge import zhihu_hot_list
from app.core.errors import AppError
from app.domains.extraction.models import InquiryExtractionRecord
from app.providers.contracts import LLMResult, LLMUsage
from app.providers.knowledge.contracts import KnowledgeErrorCode, KnowledgeProviderError
from app.providers.knowledge.zhihu_hot import ZhihuHotListClient, select_industry

from tests.conftest import TestingSession, requires_db

pytestmark = requires_db

SECRET = "test-access-secret"


def _hot_response(items):
    return httpx.Response(200, json={"Code": 0, "Message": "success", "Data": {"Total": len(items), "Items": items}})


def test_hot_list_returns_items_and_filters_industry_topics():
    items = [
        {"Title": "2026 出海品牌如何应对欧盟关税", "Url": "https://www.zhihu.com/question/1", "Summary": "跨境合规"},
        {"Title": "跨境电商亚马逊选品讨论", "Url": "https://www.zhihu.com/question/2", "Summary": ""},
        {"Title": "某娱乐新闻", "Url": "https://www.zhihu.com/question/3", "Summary": ""},
    ]

    def handler(request):
        assert request.url.path == "/api/v1/content/hot_list"
        assert request.headers["Authorization"] == f"Bearer {SECRET}"
        return _hot_response(items)

    chosen = select_industry(items, limit=2)
    assert chosen[0]["Title"].startswith("2026 出海品牌")
    assert len(chosen) == 2  # 行业条目优先，不足用全量补齐

    documents = ZhihuHotListClient(access_secret=SECRET, transport=httpx.MockTransport(handler), max_retries=0)
    import asyncio

    assert len(asyncio.run(documents.fetch(limit=5))) == 3


def test_hot_list_requires_secret():
    import asyncio

    client = ZhihuHotListClient(access_secret="", transport=httpx.MockTransport(lambda request: _hot_response([])))
    with pytest.raises(KnowledgeProviderError) as excinfo:
        asyncio.run(client.fetch())
    assert excinfo.value.code == KnowledgeErrorCode.AUTH


def test_hot_list_endpoint_maps_provider_error_without_500(monkeypatch):
    class _UnavailableClient:
        async def fetch(self, limit=10):
            raise KnowledgeProviderError(KnowledgeErrorCode.AUTH, "Access Secret 未配置")

    monkeypatch.setattr("app.api.knowledge.ZhihuHotListClient", _UnavailableClient)
    with pytest.raises(AppError) as excinfo:
        zhihu_hot_list(limit=1, session=None)
    assert excinfo.value.status_code == 503
    assert excinfo.value.code == "PROVIDER_AUTH_FAILED"
    assert excinfo.value.message == "Access Secret 未配置"


def _structured(content: str):
    class _Provider:
        model_name = "fake"

        async def generate_structured(self, *, messages, output_schema, **kwargs):
            # 断言提示词要求脱敏，且不包含可识别客户信息
            user_message = messages[-1].content
            assert "脱敏" in messages[0].content
            assert "Nordlicht" not in user_message
            return LLMResult(
                data=output_schema.model_validate(json.loads(content)),
                provider="deepseek",
                model="fake",
                usage=LLMUsage(1, 2, 3),
                latency_ms=5,
                finish_reason="stop",
                raw_content="{}",
            )

    return _Provider()


def test_question_draft_is_generated_from_gaps_and_desensitised():
    import hashlib

    from app.domains.inquiry.models import Inquiry

    with TestingSession() as session:
        inquiry = Inquiry(
            subject="ANC earbuds for Germany",
            raw_text="We need 1000 ANC earbuds for the German retail market.",
            source_type="TEXT",
            content_hash=hashlib.sha256(b"anc-germany").hexdigest(),
        )
        session.add(inquiry)
        session.flush()
        session.add(
            InquiryExtractionRecord(
                inquiry_id=inquiry.id,
                status="SUCCESS",
                provider_code="deepseek",
                model="m",
                structured_data={
                    "customer": {"company_name": {"value": "Nordlicht GmbH", "status": "CONFIRMED"}},
                    "products": [
                        {
                            "product_type": {"value": "ANC 耳机", "status": "CONFIRMED"},
                            "certification_requirements": {"value": ["CE"], "status": "NEEDS_CONFIRMATION"},
                        }
                    ],
                    "business": {"target_market": {"value": "德国", "status": "CONFIRMED"}},
                    "missing_fields": ["expected_delivery"],
                    "clarification_questions": ["最早交期是什么时候？"],
                },
            )
        )
        session.commit()
        inquiry_id = inquiry.id

    with TestingSession() as session:
        draft = await_call(
            ZhihuQuestionService(session).draft(inquiry_id, _structured(
                '{"title":"出口德国 ANC 耳机需要哪些认证？","body":"我们接到一笔德国采购询盘，客户关注 CE 与 RoHS 覆盖范围。想请教同行：首次报价前应确认哪些合规文件？","topics":["外贸","欧盟认证","跨境合规"]}'
            ))
        )

    assert "认证" in draft["title"]
    assert "Nordlicht" not in draft["body"]
    assert "Nordlicht" not in draft["title"]
    assert "12 EUR" not in draft["body"]
    assert draft["topics"]
    assert draft["usage_note"]


def test_question_draft_refuses_when_there_is_no_gap():
    import hashlib

    from app.core.errors import AppError
    from app.domains.inquiry.models import Inquiry

    with TestingSession() as session:
        inquiry = Inquiry(
            subject="完整询盘",
            raw_text="Please quote 1000 units, all specs confirmed.",
            source_type="TEXT",
            content_hash=hashlib.sha256(b"complete").hexdigest(),
        )
        session.add(inquiry)
        session.commit()
        inquiry_id = inquiry.id

    with TestingSession() as session:
        with pytest.raises(AppError) as excinfo:
            await_call(ZhihuQuestionService(session).draft(inquiry_id, _structured("{}")))
    assert excinfo.value.code == "NO_GAP_TO_ASK"


def await_call(coro):
    import asyncio

    return asyncio.run(coro)
