"""Provider-neutral LLM and embedding interfaces.

The chat, RAG and lead services depend only on these types, so another provider can be
added by implementing `LLMProvider` without touching them.
"""

from dataclasses import dataclass, field
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel

Role = Literal["system", "user", "assistant"]
T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass
class LLMResult:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float | None = None
    latency_ms: int = 0
    attempts: int = 1
    parsed: BaseModel | None = field(default=None, repr=False)


class LLMError(Exception):
    """Base error. `retryable` tells the retry loop whether trying again can help."""

    code = "llm_error"
    retryable = False

    def __init__(self, message: str = "The AI provider returned an error"):
        super().__init__(message)
        self.message = message


class LLMTimeoutError(LLMError):
    code = "llm_timeout"
    retryable = True


class LLMRateLimitError(LLMError):
    code = "llm_rate_limited"
    retryable = True


class LLMUnavailableError(LLMError):
    code = "llm_unavailable"
    retryable = True


class LLMAuthError(LLMError):
    code = "llm_auth_failed"


class LLMBadRequestError(LLMError):
    code = "llm_bad_request"


class LLMNotConfiguredError(LLMError):
    code = "llm_not_configured"


class LLMProvider(Protocol):
    name: str
    model: str

    async def complete(self, messages: list[ChatMessage], *, max_tokens: int | None = None,
                       temperature: float | None = None) -> LLMResult: ...

    async def complete_structured(self, messages: list[ChatMessage], schema: type[T], *,
                                  max_tokens: int | None = None) -> LLMResult: ...


class EmbeddingProvider(Protocol):
    name: str
    model: str
    dimension: int

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...
