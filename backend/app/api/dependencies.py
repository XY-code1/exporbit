from fastapi import Depends
from typing import AsyncGenerator

from app.providers.contracts import LLMProvider
from app.providers.deepseek import DeepSeekProvider


async def get_llm_provider() -> AsyncGenerator[LLMProvider, None]:
    provider = DeepSeekProvider()
    try:
        yield provider
    finally:
        await provider.close()
