"""Test doubles for external AI services. Automated tests never call xAI."""

import hashlib
import math
import re

from app.llm.base import ChatMessage, LLMResult, T

DIM = 384


class FakeEmbeddingProvider:
    """Deterministic bag-of-words hashing embedder: texts sharing words get similar vectors."""

    name = "fake"
    model = "fake-hash-embedder"
    dimension = DIM

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * DIM
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            if len(word) < 3:
                continue
            idx = int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM
            v[idx] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class FakeLLM:
    """Records prompts and returns scripted replies (or raises scripted errors)."""

    name = "fake"
    model = "fake-grok"

    def __init__(self):
        self.calls: list[list[ChatMessage]] = []
        self.replies: list[str | Exception] = []
        self.structured: list[object] = []
        self.default_reply = "Thanks for your question. Here is what I found."

    async def complete(self, messages, *, max_tokens=None, temperature=None) -> LLMResult:
        self.calls.append(messages)
        reply = self.replies.pop(0) if self.replies else self.default_reply
        if isinstance(reply, Exception):
            raise reply
        return LLMResult(content=reply, model=self.model, prompt_tokens=100, completion_tokens=20, latency_ms=5)

    async def complete_structured(self, messages, schema: type[T], *, max_tokens=None) -> LLMResult:
        self.calls.append(messages)
        item = self.structured.pop(0) if self.structured else schema()
        if isinstance(item, Exception):
            raise item
        parsed = item if isinstance(item, schema) else schema.model_validate(item)
        return LLMResult(content=parsed.model_dump_json(), model=self.model, prompt_tokens=80,
                         completion_tokens=30, parsed=parsed)
