"""知乎开放能力 API：热榜风向 + 社区求助草稿。"""
import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_llm_provider
from app.application.zhihu_question_service import ZhihuQuestionService
from app.core.errors import AppError
from app.infrastructure.database import get_session
from app.providers.contracts import LLMProvider
from app.providers.knowledge.contracts import KnowledgeProviderError
from app.providers.knowledge.zhihu_hot import ZhihuHotListClient, select_industry

router = APIRouter(tags=["zhihu"])


@router.get("/zhihu/hot-list")
def zhihu_hot_list(limit: int = 6, session: Session = Depends(get_session)):
    """知乎热榜里与出海/跨境相关的条目（行业风向）。"""
    try:
        items = asyncio.run(ZhihuHotListClient().fetch(limit=limit * 3))
    except KnowledgeProviderError as exc:
        # KnowledgeProviderError deliberately exposes only Exception text,
        # a stable code and redacted details.  It has no `.message` attribute.
        raise AppError(exc.code.value, str(exc), 503, exc.details) from None
    chosen = select_industry(items, limit)
    return {"items": chosen, "total": len(chosen)}


@router.post("/inquiries/{inquiry_id}/zhihu-question-draft")
async def zhihu_question_draft(
    inquiry_id: UUID,
    session: Session = Depends(get_session),
    provider: LLMProvider = Depends(get_llm_provider),
):
    """把询盘的信息缺口脱敏成一条知乎提问草稿，向社区同行求助。"""
    return await ZhihuQuestionService(session).draft(inquiry_id, provider)
