"""知乎开放平台 LIVE 适配器。

三类真实 Provider，共用同一套 Bearer 鉴权与错误映射：

- `ZhihuSearchProvider`（`zhihu_live`）：站内搜索，来源类别 `ZHIHU`
- `ZhihuGlobalSearchProvider`（`global_search`）：全网搜索，来源类别 `OVERSEAS`
- `ZhihuDirectAnswerProvider`（`zhihu_direct_answer`）：直答综合研判

协议来自知乎开放平台官方文档（`zhihu-cli` Skill `references/http-api.md`）：

- `GET /api/v1/content/{zhihu_search|global_search}?Query=...&Count=...`
- `GET /api/v1/content/hot_list`
- `POST /v1/chat/completions`（直答，`stream=false`）
- Header：`Authorization: Bearer <access_secret>` + `X-Request-Timestamp`（秒级）

边界（docs/ZHIHU_LIVE_DECISION_S3.md）：

- Access Secret 只在服务端读取，**绝不**进入错误信息、日志或响应。
- `Code=20001` → 鉴权失败；`30001` → 频率限制；其余非 0 → 不可用。
- 搜索可以一次返回多条（`fetch_many`），每条带社区信号（赞/评论/权威等级）。
- 直答是**生成式**回答，明确标注需人工核实，不冒充原始资料。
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
_ZHIDA_PATH = "/v1/chat/completions"

_CODE_OK = 0
_CODE_AUTH = 20001
_CODE_RATE_LIMIT = 30001

_RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
_MAX_BACKOFF_SECONDS = 8.0

_USAGE_NOTE_ZHIHU = "来自知乎开放平台站内搜索，仅作社区经验参考，不代表法规或官方事实。"
_USAGE_NOTE_GLOBAL = "来自知乎开放平台全网搜索，仅作公开资料参考，需自行核实。"
_USAGE_NOTE_ZHIDA = "知乎直答综合研判：由官方直答先检索后生成，引用与结论需人工核实。"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _strip_highlight(text: str) -> str:
    """去掉搜索摘要里的高亮标签（`<em>`/`</em>`）。"""
    return text.replace("<em>", "").replace("</em>", "")


def _format_document(
    *,
    item: dict,
    category: SourceCategory,
    usage_note: str,
    meta: dict | None = None,
) -> SourceDocument:
    title = str(item.get("Title") or "").strip()
    body = _strip_highlight(str(item.get("ContentText") or "")).strip()
    content_type = str(item.get("ContentType") or "").strip()
    author = str(item.get("AuthorName") or "").strip()

    parts = [title]
    if body:
        parts.append(body)
    meta_line = []
    if content_type:
        meta_line.append(f"类型：{content_type}")
    if author:
        meta_line.append(f"作者：{author}")
    for label, key in (("赞同", "VoteUpCount"), ("评论", "CommentCount"), ("权威等级", "AuthorityLevel")):
        value = item.get(key)
        if value not in (None, ""):
            meta_line.append(f"{label}：{value}")
    if meta_line:
        parts.append("｜".join(meta_line))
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
        meta=meta,
    )


class _ZhihuHttpProvider:
    """搜索类 Provider 的公共实现。"""

    code: str = ""
    category: SourceCategory = SourceCategory.ZHIHU
    path: str = _ZHIHU_SEARCH_PATH
    usage_note: str = _USAGE_NOTE_ZHIHU
    result_count: int = 5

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
        """返回第一条，保持既有调用方语义。"""
        return (await self.fetch_many(query))[0]

    async def fetch_many(self, query: str) -> list[SourceDocument]:
        """一次返回前 N 条结果，带社区信号（赞/评论/权威等级）。"""
        if not self._secret:
            raise KnowledgeProviderError(
                KnowledgeErrorCode.AUTH, "知乎 Access Secret 未配置（ZHIHU_ACCESS_SECRET）"
            )
        term = (query or "").strip()
        if not term:
            raise KnowledgeProviderError(KnowledgeErrorCode.NOT_FOUND, "搜索词为空")

        url = f"{self._base_url}{self.path}"
        params = {"Query": term, "Count": str(self.result_count)}
        headers = self._headers()

        try:
            payload = await self._get_with_retry(url, params, headers)
        except KnowledgeProviderError:
            raise
        except Exception as exc:
            raise KnowledgeProviderError(
                KnowledgeErrorCode.UNAVAILABLE,
                "知乎开放平台请求失败",
                details={"code": self.code, "type": type(exc).__name__},
            ) from None

        code = payload.get("Code")
        if code != _CODE_OK:
            raise self._error_for_code(code, payload.get("Message"))

        items = ((payload.get("Data") or {}).get("Items")) or []
        documents = [
            _format_document(
                item=item,
                category=self.category,
                usage_note=self.usage_note,
                meta={
                    "content_type": item.get("ContentType"),
                    "author": item.get("AuthorName"),
                    "voteup": item.get("VoteUpCount"),
                    "comments": item.get("CommentCount"),
                    "authority": item.get("AuthorityLevel"),
                },
            )
            for item in items[: self.result_count]
        ]
        if not documents:
            raise KnowledgeProviderError(
                KnowledgeErrorCode.NOT_FOUND, "知乎开放平台搜索无结果", details={"code": self.code, "query": term}
            )
        return documents

    async def health(self) -> ProviderHealth:
        # 不发请求：额度按自然日计，健康检查不应消耗业务额度。
        if not self._secret:
            return ProviderHealth("UNAVAILABLE", "Access Secret 未配置")
        return ProviderHealth("AVAILABLE", "未发起探测以避免消耗额度")

    def _headers(self) -> dict:
        # 时间戳必须每次请求现取；Secret 只出现在 header，不写日志。
        return {
            "Authorization": f"Bearer {self._secret}",
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        }

    def _error_for_code(self, code: object, message: object) -> KnowledgeProviderError:
        text = str(message or "").strip()
        if code == _CODE_AUTH:
            return KnowledgeProviderError(KnowledgeErrorCode.AUTH, "知乎开放平台鉴权失败", details={"code": code})
        if code == _CODE_RATE_LIMIT:
            return KnowledgeProviderError(KnowledgeErrorCode.RATE_LIMIT, "知乎开放平台触发频率限制", details={"code": code})
        return KnowledgeProviderError(
            KnowledgeErrorCode.UNAVAILABLE, "知乎开放平台返回错误", details={"code": code, "message": text}
        )

    async def _get_with_retry(self, url: str, params: dict, headers: dict) -> dict:
        return await self._request_with_retry("GET", url, headers, params)

    async def _post_with_retry(self, url: str, headers: dict, body: dict) -> dict:
        return await self._request_with_retry("POST", url, headers, None, body)

    async def _request_with_retry(self, method: str, url: str, headers: dict, params: dict | None, body: dict | None = None) -> dict:
        attempt = 0
        while True:
            attempt += 1
            try:
                async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                    response = await client.request(method, url, params=params, headers=headers, json=body)
            except Exception as exc:
                if attempt <= self._max_retries:
                    await self._sleep(self._backoff(attempt))
                    continue
                raise KnowledgeProviderError(
                    KnowledgeErrorCode.UNAVAILABLE,
                    "知乎开放平台连接失败",
                    details={"code": self.code, "type": type(exc).__name__},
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
                KnowledgeErrorCode.UNAVAILABLE, "知乎开放平台请求失败", details={"status": response.status_code}
            )

    def _backoff(self, attempt: int) -> float:
        return min(2 ** (attempt - 1), _MAX_BACKOFF_SECONDS) * (0.5 + random.random())


class ZhihuSearchProvider(_ZhihuHttpProvider):
    code = "zhihu_live"
    category = SourceCategory.ZHIHU
    path = _ZHIHU_SEARCH_PATH
    usage_note = _USAGE_NOTE_ZHIHU
    result_count = 5  # 官方上限 10


class ZhihuGlobalSearchProvider(_ZhihuHttpProvider):
    code = "global_search"
    category = SourceCategory.OVERSEAS
    path = _GLOBAL_SEARCH_PATH
    usage_note = _USAGE_NOTE_GLOBAL
    result_count = 5  # 官方上限 20


class ZhihuDirectAnswerProvider(_ZhihuHttpProvider):
    """知乎直答：先检索社区与公开内容，再生成综合研判（生成式，需人工核实）。"""

    code = "zhihu_direct_answer"
    category = SourceCategory.ZHIHU
    path = _ZHIDA_PATH
    usage_note = _USAGE_NOTE_ZHIDA
    result_count = 1

    async def fetch(self, query: str) -> SourceDocument:
        if not self._secret:
            raise KnowledgeProviderError(
                KnowledgeErrorCode.AUTH, "知乎 Access Secret 未配置（ZHIHU_ACCESS_SECRET）"
            )
        term = (query or "").strip()
        if not term:
            raise KnowledgeProviderError(KnowledgeErrorCode.NOT_FOUND, "搜索词为空")

        payload = await self._post_with_retry(
            f"{self._base_url}{self.path}",
            self._headers(),
            {
                "model": settings.zhihu_zhida_model,
                "messages": [{"role": "user", "content": term}],
                "stream": False,
            },
        )
        message = (((payload.get("choices") or [{}])[0]).get("message") or {})
        content = str(message.get("content") or "").strip()
        if not content:
            raise KnowledgeProviderError(KnowledgeErrorCode.NOT_FOUND, "知乎直答无结果", details={"code": self.code})
        model = payload.get("model") or settings.zhihu_zhida_model
        return SourceDocument(
            title="知乎直答 · 综合研判",
            canonical_url=None,
            content=f"{content}\n\n（来源：知乎直答 {model}，先检索后生成，需人工核实引用）",
            source_category=self.category,
            provider_mode=ProviderMode.LIVE,
            is_demo=False,
            publisher="知乎直答",
            published_at=_now(),
            usage_note=self.usage_note,
            meta={"content_type": "直答综合研判", "model": model},
        )
