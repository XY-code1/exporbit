"""知乎开放平台 LIVE 适配器。

两个真实 Provider，共用同一套 Bearer 鉴权与错误映射：

- `ZhihuSearchProvider`（`zhihu_live`）：站内搜索，来源类别 `ZHIHU`
- `ZhihuGlobalSearchProvider`（`global_search`）：全网搜索，来源类别 `OVERSEAS`

协议来自知乎开放平台官方文档（`zhihu-cli` Skill `references/http-api.md`，
核验时间 2026-07-16）：

- `GET /api/v1/content/{zhihu_search|global_search}?Query=...&Count=...`
- Header：`Authorization: Bearer <access_secret>` + `X-Request-Timestamp`（秒级）
- 响应 `{"Code":0,"Message":"success","Data":{"Items":[...]}}`

边界（与 docs/ZHIHU_PROVIDER_DECISION.md 一致，只是授权前提已由官方开放平台满足）：

- Access Secret 只在服务端读取，**绝不**进入错误信息、日志或响应。
- `Code=20001` → 鉴权失败；`30001` → 频率限制；其余非 0 → 不可用。
- 搜索无结果是真实的业务状态，抛 `PROVIDER_NOT_FOUND`，不伪装成有内容。
- 429/5xx/超时按指数退避重试；4xx 配置类错误不重试。
- `health()` 不发请求，避免无谓消耗额度。
"""
from __future__ import annotations

import asyncio
import random
import time
from datetime import datetime, timezone
from typing import Awaitable, Callable

import httpx

from app.core.config import settings
from app.providers.knowledge.contracts import (
    KnowledgeErrorCode,
    KnowledgeProviderError,
    ProviderHealth,
    ProviderMode,
    SourceCategory,
    SourceDocument,
)

_ZHIHU_SEARCH_PATH = "/api/v1/content/zhihu_search"
_GLOBAL_SEARCH_PATH = "/api/v1/content/global_search"

# 官方错误码（http-api.md「错误码说明」）。
_CODE_OK = 0
_CODE_PARAMETER = 10001
_CODE_AUTH = 20001
_CODE_RATE_LIMIT = 30001

_RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
_MAX_BACKOFF_SECONDS = 8.0

_USAGE_NOTE_ZHIHU = "来自知乎开放平台站内搜索，仅作社区经验参考，不代表法规或官方事实。"
_USAGE_NOTE_GLOBAL = "来自知乎开放平台全网搜索，仅作公开资料参考，需自行核实。"


def _strip_highlight(text: str) -> str:
    """去掉搜索摘要里的高亮标签（`<em>`/`</em>`）。"""
    return text.replace("<em>", "").replace("</em>", "")


def _format_document(
    *,
    item: dict,
    category: SourceCategory,
    usage_note: str,
) -> SourceDocument:
    title = str(item.get("Title") or "").strip()
    body = _strip_highlight(str(item.get("ContentText") or "")).strip()
    content_type = str(item.get("ContentType") or "").strip()
    author = str(item.get("AuthorName") or "").strip()
    voteup = item.get("VoteUpCount")
    comments = item.get("CommentCount")
    authority = str(item.get("AuthorityLevel") or "").strip()

    parts = [title]
    if body:
        parts.append(body)
    meta = []
    if content_type:
        meta.append(f"类型：{content_type}")
    if author:
        meta.append(f"作者：{author}")
    if voteup is not None:
        meta.append(f"赞同：{voteup}")
    if comments is not None:
        meta.append(f"评论：{comments}")
    if authority:
        meta.append(f"权威等级：{authority}")
    if meta:
        parts.append("｜".join(meta))
    parts.append(usage_note)

    published_at: datetime | None = None
    edit_time = item.get("EditTime")
    if isinstance(edit_time, int) and edit_time > 0:
        published_at = datetime.fromtimestamp(edit_time, tz=timezone.utc)

    return SourceDocument(
        title=title or "知乎搜索结果",
        canonical_url=str(item.get("Url") or "").strip() or None,
        content="\n".join(parts).strip(),
        source_category=category,
        provider_mode=ProviderMode.LIVE,
        is_demo=False,
        publisher=author or None,
        published_at=published_at,
        usage_note=usage_note,
    )


class _ZhihuHttpProvider:
    """两个知乎搜索 Provider 的公共实现。"""

    code: str = ""
    category: SourceCategory = SourceCategory.ZHIHU
    path: str = _ZHIHU_SEARCH_PATH
    usage_note: str = _USAGE_NOTE_ZHIHU
    default_count: int = 10
    max_count: int = 10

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

    async def fetch(self, query: str) -> SourceDocument:
        if not self._secret:
            raise KnowledgeProviderError(
                KnowledgeErrorCode.AUTH, "知乎 Access Secret 未配置（ZHIHU_ACCESS_SECRET）"
            )
        term = (query or "").strip()
        if not term:
            raise KnowledgeProviderError(KnowledgeErrorCode.NOT_FOUND, "搜索词为空")

        url = f"{self._base_url}{self.path}"
        params = {"Query": term, "Count": str(min(self.default_count, self.max_count))}
        # 时间戳必须每次请求现取；Secret 只出现在 header，不写日志。
        headers = {
            "Authorization": f"Bearer {self._secret}",
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        }

        try:
            payload = await self._get_with_retry(url, params, headers)
        except KnowledgeProviderError:
            raise
        except Exception as exc:  # httpx 超时/连接错误等
            raise KnowledgeProviderError(
                KnowledgeErrorCode.UNAVAILABLE,
                "知乎开放平台请求失败",
                {"code": self.code, "type": type(exc).__name__},
            ) from None

        code = payload.get("Code")
        if code != _CODE_OK:
            raise self._error_for_code(code, payload.get("Message"))

        items = ((payload.get("Data") or {}).get("Items")) or []
        if not items:
            raise KnowledgeProviderError(
                KnowledgeErrorCode.NOT_FOUND, "知乎开放平台搜索无结果", details={"code": self.code, "query": term}
            )
        return _format_document(item=items[0], category=self.category, usage_note=self.usage_note)

    async def health(self) -> ProviderHealth:
        # 不发请求：额度按自然日计，健康检查不应消耗业务额度。
        if not self._secret:
            return ProviderHealth("UNAVAILABLE", "Access Secret 未配置")
        return ProviderHealth("AVAILABLE", "未发起探测以避免消耗额度")

    def _error_for_code(self, code: object, message: object) -> KnowledgeProviderError:
        text = str(message or "").strip()
        if code == _CODE_AUTH:
            return KnowledgeProviderError(KnowledgeErrorCode.AUTH, "知乎开放平台鉴权失败", details={"code": code})
        if code == _CODE_RATE_LIMIT:
            return KnowledgeProviderError(KnowledgeErrorCode.RATE_LIMIT, "知乎开放平台触发频率限制", details={"code": code})
        return KnowledgeProviderError(
            KnowledgeErrorCode.UNAVAILABLE,
            "知乎开放平台返回错误",
            {"code": code, "message": text},
        )

    async def _get_with_retry(self, url: str, params: dict, headers: dict) -> dict:
        attempt = 0
        while True:
            attempt += 1
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout, transport=self._transport
                ) as client:
                    response = await client.get(url, params=params, headers=headers)
            except Exception as exc:
                if attempt <= self._max_retries:
                    await self._sleep(self._backoff(attempt))
                    continue
                raise KnowledgeProviderError(
                    KnowledgeErrorCode.UNAVAILABLE,
                    "知乎开放平台连接失败",
                    {"code": self.code, "type": type(exc).__name__},
                ) from None

            if response.status_code == 200:
                return response.json()

            if response.status_code in _RETRYABLE_HTTP_STATUSES and attempt <= self._max_retries:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else self._backoff(attempt)
                await self._sleep(min(delay, _MAX_BACKOFF_SECONDS))
                continue

            if response.status_code in (401, 403):
                raise KnowledgeProviderError(
                    KnowledgeErrorCode.AUTH, "知乎开放平台鉴权失败", details={"status": response.status_code}
                )
            if response.status_code == 429:
                raise KnowledgeProviderError(
                    KnowledgeErrorCode.RATE_LIMIT, "知乎开放平台触发频率限制", details={"status": 429}
                )
            raise KnowledgeProviderError(
                KnowledgeErrorCode.UNAVAILABLE,
                "知乎开放平台请求失败",
                {"status": response.status_code},
            )

    def _backoff(self, attempt: int) -> float:
        return min(2 ** (attempt - 1), _MAX_BACKOFF_SECONDS) * (0.5 + random.random())


class ZhihuSearchProvider(_ZhihuHttpProvider):
    code = "zhihu_live"
    category = SourceCategory.ZHIHU
    path = _ZHIHU_SEARCH_PATH
    usage_note = _USAGE_NOTE_ZHIHU
    default_count = 10
    max_count = 10


class ZhihuGlobalSearchProvider(_ZhihuHttpProvider):
    code = "global_search"
    category = SourceCategory.OVERSEAS
    path = _GLOBAL_SEARCH_PATH
    usage_note = _USAGE_NOTE_GLOBAL
    default_count = 10
    max_count = 20
