"""知乎热榜（行业风向）。

与询盘无关的公开能力：用于在工作台展示「出海 / 跨境」相关热议，帮助业务员
预判买家关切。协议见官方 `references/http-api.md`「知乎热榜 API」。

- `GET /api/v1/content/hot_list?Limit=...`（默认 30，最大 30）
- Bearer + `X-Request-Timestamp`
- 额度按自然日计；本模块不做缓存由调用方决定，失败显式抛出。
"""
from __future__ import annotations

import asyncio
import random
import time
from typing import Awaitable, Callable

import httpx

from app.core.config import settings
from app.providers.knowledge.contracts import KnowledgeErrorCode, KnowledgeProviderError

_HOT_PATH = "/api/v1/content/hot_list"
_CODE_OK = 0
_CODE_AUTH = 20001
_CODE_RATE_LIMIT = 30001
_RETRYABLE = frozenset({429, 500, 502, 503, 504})

# 与「出海 / 跨境」相关的关键词，用于从全量热榜里挑出行业风向。
_INDUSTRY_KEYWORDS = ("出海", "跨境", "外贸", "关税", "亚马逊", "跨境电商", "海外", "进口", "出口", "汇率", "欧盟", "认证")


class ZhihuHotListClient:
    def __init__(
        self,
        *,
        access_secret: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self._secret = access_secret if access_secret is not None else (settings.zhihu_access_secret or "")
        self._base_url = (base_url or settings.zhihu_base_url).rstrip("/")
        self._timeout = timeout_seconds or settings.zhihu_timeout_seconds
        self._max_retries = max_retries if max_retries is not None else settings.zhihu_max_retries
        self._transport = transport
        self._sleep = sleep

    async def fetch(self, limit: int = 10) -> list[dict]:
        if not self._secret:
            raise KnowledgeProviderError(
                KnowledgeErrorCode.AUTH, "知乎 Access Secret 未配置（ZHIHU_ACCESS_SECRET）"
            )
        headers = {
            "Authorization": f"Bearer {self._secret}",
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        }
        attempt = 0
        while True:
            attempt += 1
            try:
                async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                    response = await client.get(
                        f"{self._base_url}{_HOT_PATH}",
                        params={"Limit": str(min(max(limit, 1), 30))},
                        headers=headers,
                    )
            except Exception as exc:
                if attempt <= self._max_retries:
                    await self._sleep(self._backoff(attempt))
                    continue
                raise KnowledgeProviderError(
                    KnowledgeErrorCode.UNAVAILABLE, "知乎热榜请求失败", details={"type": type(exc).__name__}
                ) from None

            if response.status_code == 200:
                payload = response.json()
                if payload.get("Code") == _CODE_OK:
                    return ((payload.get("Data") or {}).get("Items")) or []
                code = payload.get("Code")
                if code == _CODE_AUTH:
                    raise KnowledgeProviderError(KnowledgeErrorCode.AUTH, "知乎开放平台鉴权失败", details={"code": code})
                if code == _CODE_RATE_LIMIT:
                    raise KnowledgeProviderError(KnowledgeErrorCode.RATE_LIMIT, "知乎开放平台触发频率限制", details={"code": code})
                raise KnowledgeProviderError(
                    KnowledgeErrorCode.UNAVAILABLE, "知乎热榜返回错误", details={"code": code}
                )
            if response.status_code in _RETRYABLE and attempt <= self._max_retries:
                await self._sleep(self._backoff(attempt))
                continue
            if response.status_code in (401, 403):
                raise KnowledgeProviderError(KnowledgeErrorCode.AUTH, "知乎开放平台鉴权失败", details={"status": response.status_code})
            if response.status_code == 429:
                raise KnowledgeProviderError(KnowledgeErrorCode.RATE_LIMIT, "知乎开放平台触发频率限制", details={"status": 429})
            raise KnowledgeProviderError(
                KnowledgeErrorCode.UNAVAILABLE, "知乎热榜请求失败", details={"status": response.status_code}
            )

    def _backoff(self, attempt: int) -> float:
        return min(2 ** (attempt - 1), 8.0) * (0.5 + random.random())


def select_industry(items: list[dict], limit: int = 6) -> list[dict]:
    """优先返回与出海/跨境相关的条目，不足时用全量补齐。"""
    matched = [
        item for item in items
        if any(keyword in (str(item.get("Title") or "") + str(item.get("Summary") or "")) for keyword in _INDUSTRY_KEYWORDS)
    ]
    chosen = matched[:limit]
    if len(chosen) < limit:
        seen = {item.get("Url") for item in chosen}
        for item in items:
            if item.get("Url") in seen:
                continue
            chosen.append(item)
            if len(chosen) >= limit:
                break
    return chosen
