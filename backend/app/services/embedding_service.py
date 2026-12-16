"""Embedding providers.

`local` runs an open-source model (default BAAI/bge-small-en-v1.5, 384 dimensions) on CPU in the
worker through fastembed, so no extra API key is needed. `xai` calls xAI's /v1/embeddings endpoint
when the account has an embedding model. Both return L2-normalised vectors for cosine search.
"""

import asyncio
import math
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import ValidationFailedError
from app.llm.base import LLMAuthError, LLMError, LLMNotConfiguredError
from app.services.grok_service import with_retries

# BGE models expect this instruction on queries (not on documents) for retrieval.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


class LocalEmbeddingProvider:
    name = "local"

    def __init__(self, model: str | None = None, dimension: int | None = None):
        self.model = model or settings.embedding_model
        self.dimension = dimension or settings.embedding_dimension
        self._model: Any = None
        self._lock = asyncio.Lock()

    async def _load(self) -> Any:
        async with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding

                self._model = await asyncio.to_thread(TextEmbedding, self.model,
                                                      cache_dir=settings.embedding_cache_dir)
        return self._model

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        model = await self._load()
        vectors = await asyncio.to_thread(lambda: [list(map(float, v)) for v in model.embed(texts)])
        for v in vectors:
            if len(v) != self.dimension:
                raise ValidationFailedError(
                    f"Embedding model returned {len(v)} dimensions, expected {self.dimension}")
        return [normalize(v) for v in vectors]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return await self._embed(texts)

    async def embed_query(self, text: str) -> list[float]:
        prefix = BGE_QUERY_PREFIX if "bge" in self.model.lower() else ""
        return (await self._embed([prefix + text]))[0]


class XAIEmbeddingProvider:
    name = "xai"
    batch_size = 64

    def __init__(self):
        if not settings.xai_embedding_model:
            raise LLMNotConfiguredError("XAI_EMBEDDING_MODEL is not set")
        self.model = settings.xai_embedding_model
        self.dimension = settings.embedding_dimension
        self._url = f"https://{settings.grok_base_url}/v1/embeddings"

    async def _request(self, texts: list[str]) -> list[list[float]]:
        if not settings.grok_api_key:
            raise LLMNotConfiguredError("GROK_API_KEY is not set")

        async def call() -> list[list[float]]:
            async with httpx.AsyncClient(timeout=settings.grok_timeout_seconds) as client:
                resp = await client.post(self._url, json={"model": self.model, "input": texts},
                                         headers={"Authorization": f"Bearer {settings.grok_api_key}"})
            if resp.status_code in (401, 403):
                raise LLMAuthError("xAI rejected the API key")
            if resp.status_code == 429 or resp.status_code >= 500:
                err = LLMError(f"xAI embeddings returned {resp.status_code}")
                err.retryable = True
                raise err
            if resp.status_code >= 400:
                raise LLMError(f"xAI embeddings returned {resp.status_code}")
            data = sorted(resp.json()["data"], key=lambda d: d["index"])
            return [normalize(d["embedding"]) for d in data]

        vectors, _ = await with_retries(call, max_retries=settings.grok_max_retries)
        return vectors

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            out.extend(await self._request(texts[i:i + self.batch_size]))
        return out

    async def embed_query(self, text: str) -> list[float]:
        return (await self._request([text]))[0]
