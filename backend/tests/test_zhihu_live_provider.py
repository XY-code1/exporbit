"""知乎 LIVE Provider 契约测试（全部离线 mock，不消耗额度）。"""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.providers.knowledge.contracts import (
    KnowledgeErrorCode,
    KnowledgeProviderError,
    ProviderMode,
    SourceCategory,
)
from app.providers.knowledge.zhihu import ZhihuGlobalSearchProvider, ZhihuSearchProvider

SECRET = "test-access-secret"


def _item(**overrides):
    item = {
        "Title": "蓝牙耳机出口德国怎么选认证",
        "ContentType": "Answer",
        "ContentID": "123",
        "ContentText": "进入欧盟需要 <em>CE</em> 标识，电池产品另有要求。",
        "Url": "https://www.zhihu.com/answer/123?utm_medium=openapi_platform",
        "CommentCount": 12,
        "VoteUpCount": 88,
        "AuthorName": "外贸老王",
        "AuthorityLevel": "3",
        "EditTime": 1710000000,
    }
    item.update(overrides)
    return item


def _mock_transport(handler):
    return httpx.MockTransport(handler)


def _search_response(items, code=0, message="success"):
    return httpx.Response(200, json={"Code": code, "Message": message, "Data": {"Items": items}})


def _provider(transport, **kwargs):
    return ZhihuSearchProvider(access_secret=SECRET, transport=transport, **kwargs)


async def _noop_sleep(_seconds):
    return None


def test_zhihu_search_returns_live_document():
    def handler(request):
        assert request.url.path == "/api/v1/content/zhihu_search"
        assert request.url.params["Query"] == "德国 CE 认证"
        assert request.headers["Authorization"] == f"Bearer {SECRET}"
        assert request.headers["X-Request-Timestamp"].isdigit()
        return _search_response([_item()])

    document = asyncio.run(_provider(_mock_transport(handler)).fetch("德国 CE 认证"))

    assert document.provider_mode == ProviderMode.LIVE
    assert document.is_demo is False
    assert document.source_category == SourceCategory.ZHIHU
    assert document.title == "蓝牙耳机出口德国怎么选认证"
    # 高亮标签必须清掉，避免污染证据快照
    assert "<em>" not in document.content and "</em>" not in document.content
    assert "CE 标识" in document.content
    assert document.publisher == "外贸老王"
    assert document.canonical_url.startswith("https://www.zhihu.com/answer/123")
    assert document.published_at is not None
    assert "不代表法规" in document.usage_note


def test_global_search_is_categorised_as_overseas():
    def handler(request):
        assert request.url.path == "/api/v1/content/global_search"
        return _search_response([_item(Title="EU wireless equipment compliance")])

    document = asyncio.run(
        ZhihuGlobalSearchProvider(access_secret=SECRET, transport=_mock_transport(handler)).fetch(
            "EU wireless compliance"
        )
    )

    assert document.source_category == SourceCategory.OVERSEAS
    assert document.is_demo is False


def test_missing_secret_is_an_auth_error_without_leaking_the_value():
    provider = ZhihuSearchProvider(access_secret="", transport=_mock_transport(lambda request: _search_response([])))
    with pytest.raises(KnowledgeProviderError) as excinfo:
        asyncio.run(provider.fetch("anything"))
    assert excinfo.value.code == KnowledgeErrorCode.AUTH
    assert SECRET not in str(excinfo.value)


def test_error_code_20001_maps_to_auth():
    def handler(request):
        return _search_response([], code=20001, message="鉴权失败")

    with pytest.raises(KnowledgeProviderError) as excinfo:
        asyncio.run(_provider(_mock_transport(handler)).fetch("q"))
    assert excinfo.value.code == KnowledgeErrorCode.AUTH
    assert SECRET not in json.dumps(excinfo.value.details, ensure_ascii=False)


def test_error_code_30001_maps_to_rate_limit():
    def handler(request):
        return _search_response([], code=30001, message="频率限制")

    with pytest.raises(KnowledgeProviderError) as excinfo:
        asyncio.run(_provider(_mock_transport(handler)).fetch("q"))
    assert excinfo.value.code == KnowledgeErrorCode.RATE_LIMIT


def test_empty_result_is_reported_as_not_found_not_as_content():
    def handler(request):
        return _search_response([])

    with pytest.raises(KnowledgeProviderError) as excinfo:
        asyncio.run(_provider(_mock_transport(handler)).fetch("一个不可能有结果的查询"))
    assert excinfo.value.code == KnowledgeErrorCode.NOT_FOUND


def test_transient_failure_is_retried_then_succeeds():
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503, text="unavailable")
        return _search_response([_item()])

    document = asyncio.run(
        _provider(_mock_transport(handler), max_retries=2, sleep=_noop_sleep).fetch("q")
    )
    assert document.title.startswith("蓝牙耳机")
    assert calls["count"] == 2


def test_auth_failure_is_not_retried():
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        return httpx.Response(401, text="unauthorized")

    with pytest.raises(KnowledgeProviderError) as excinfo:
        asyncio.run(
            _provider(_mock_transport(handler), max_retries=3, sleep=_noop_sleep).fetch("q")
        )
    assert excinfo.value.code == KnowledgeErrorCode.AUTH
    assert calls["count"] == 1


def test_health_does_not_call_the_network():
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        return _search_response([])

    health = asyncio.run(_provider(_mock_transport(handler)).health())
    assert health.status == "AVAILABLE"
    assert calls["count"] == 0
