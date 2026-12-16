"""Chooses the configured providers. Tests override these with fakes."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.core.config import settings
from app.llm.base import EmbeddingProvider, LLMProvider


@lru_cache
def get_llm_provider() -> LLMProvider:
    if settings.llm_provider == "grok":
        from app.services.grok_service import GrokService

        return GrokService()
    raise ValueError(f"Unknown LLM provider {settings.llm_provider}")


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    from app.services.embedding_service import LocalEmbeddingProvider, XAIEmbeddingProvider

    if settings.embedding_provider == "xai":
        return XAIEmbeddingProvider()
    return LocalEmbeddingProvider()


LLMDep = Annotated[LLMProvider, Depends(get_llm_provider)]
EmbedderDep = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]
