"""Grok (xAI) implementation of LLMProvider, using the official async xAI SDK (gRPC).

Responsibilities: model configuration, message formatting, timeouts, retries with exponential
backoff for temporary failures only, token and cost accounting, and logging that never includes
prompts, customer text or credentials.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import Any

import grpc
from xai_sdk import AsyncClient
from xai_sdk.chat import assistant, system, user

from app.core.config import settings
from app.core.logging import get_logger
from app.llm.base import (
    ChatMessage,
    LLMAuthError,
    LLMBadRequestError,
    LLMError,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMResult,
    LLMTimeoutError,
    LLMUnavailableError,
    T,
)

logger = get_logger(__name__)

_STATUS_MAP: dict[grpc.StatusCode, type[LLMError]] = {
    grpc.StatusCode.DEADLINE_EXCEEDED: LLMTimeoutError,
    grpc.StatusCode.RESOURCE_EXHAUSTED: LLMRateLimitError,
    grpc.StatusCode.UNAVAILABLE: LLMUnavailableError,
    grpc.StatusCode.INTERNAL: LLMUnavailableError,
    grpc.StatusCode.ABORTED: LLMUnavailableError,
    grpc.StatusCode.UNAUTHENTICATED: LLMAuthError,
    grpc.StatusCode.PERMISSION_DENIED: LLMAuthError,
    grpc.StatusCode.INVALID_ARGUMENT: LLMBadRequestError,
    grpc.StatusCode.NOT_FOUND: LLMBadRequestError,
    grpc.StatusCode.FAILED_PRECONDITION: LLMBadRequestError,
}


def translate_error(exc: BaseException) -> LLMError:
    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, grpc.aio.AioRpcError):
        return _STATUS_MAP.get(exc.code(), LLMError)(f"Grok request failed ({exc.code().name})")
    if isinstance(exc, TimeoutError | asyncio.TimeoutError):
        return LLMTimeoutError("Grok request timed out")
    if isinstance(exc, ConnectionError | OSError):
        return LLMUnavailableError("Could not reach Grok")
    return LLMError("Unexpected Grok error")


async def with_retries(call: Callable[[], Awaitable[Any]], *, max_retries: int, base_delay: float = 0.5,
                       max_delay: float = 8.0, attempt_timeout: float | None = None) -> tuple[Any, int]:
    """Run `call`, retrying only retryable errors with exponential backoff and jitter."""
    attempt = 0
    while True:
        attempt += 1
        try:
            coro = call()
            result = await (asyncio.wait_for(coro, attempt_timeout) if attempt_timeout else coro)
            return result, attempt
        except Exception as exc:  # noqa: BLE001 - translated below
            error = translate_error(exc)
            if not error.retryable or attempt > max_retries:
                logger.warning("llm call failed", extra={"error_code": error.code, "attempts": attempt})
                raise error from exc
            delay = min(max_delay, base_delay * 2 ** (attempt - 1)) * (0.5 + random.random() / 2)
            logger.info("llm call retry", extra={"error_code": error.code, "attempt": attempt,
                                                 "delay_s": round(delay, 2)})
            await asyncio.sleep(delay)


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float | None:
    if settings.grok_input_cost_per_million is None or settings.grok_output_cost_per_million is None:
        return None
    return round(prompt_tokens / 1e6 * settings.grok_input_cost_per_million
                 + completion_tokens / 1e6 * settings.grok_output_cost_per_million, 6)


class GrokService:
    name = "grok"

    def __init__(self, api_key: str | None = None, model: str | None = None, *, client: Any = None):
        self.model = model or settings.grok_model
        self._api_key = api_key or settings.grok_api_key
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            if not self._api_key:
                raise LLMNotConfiguredError("GROK_API_KEY is not set")
            self._client = AsyncClient(api_key=self._api_key, api_host=settings.grok_base_url,
                                       timeout=settings.grok_timeout_seconds)
        return self._client

    @staticmethod
    def _format(messages: list[ChatMessage]) -> list[Any]:
        builders = {"system": system, "user": user, "assistant": assistant}
        return [builders[m.role](m.content) for m in messages]

    def _result(self, response: Any, started: float, attempts: int, parsed: Any = None) -> LLMResult:
        usage = getattr(response, "usage", None)
        prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion = int(getattr(usage, "completion_tokens", 0) or 0)
        cost = getattr(response, "cost_usd", None)
        latency = int((time.perf_counter() - started) * 1000)
        logger.info("llm call", extra={"provider": self.name, "model": self.model, "prompt_tokens": prompt,
                                       "completion_tokens": completion, "latency_ms": latency, "attempts": attempts})
        return LLMResult(content=getattr(response, "content", "") or "", model=self.model, prompt_tokens=prompt,
                         completion_tokens=completion,
                         cost_usd=cost if cost is not None else estimate_cost(prompt, completion),
                         latency_ms=latency, attempts=attempts, parsed=parsed)

    async def complete(self, messages: list[ChatMessage], *, max_tokens: int | None = None,
                       temperature: float | None = None) -> LLMResult:
        started = time.perf_counter()

        async def call() -> Any:
            chat = self.client.chat.create(
                model=self.model, messages=self._format(messages),
                max_tokens=max_tokens or settings.grok_max_output_tokens,
                temperature=settings.grok_temperature if temperature is None else temperature)
            return await chat.sample()

        response, attempts = await with_retries(call, max_retries=settings.grok_max_retries,
                                                attempt_timeout=settings.grok_timeout_seconds)
        return self._result(response, started, attempts)

    async def complete_structured(self, messages: list[ChatMessage], schema: type[T], *,
                                  max_tokens: int | None = None) -> LLMResult:
        started = time.perf_counter()

        async def call() -> Any:
            chat = self.client.chat.create(model=self.model, messages=self._format(messages),
                                           max_tokens=max_tokens or settings.grok_max_output_tokens,
                                           temperature=0)
            return await chat.parse(schema)

        (response, parsed), attempts = await with_retries(call, max_retries=settings.grok_max_retries,
                                                          attempt_timeout=settings.grok_timeout_seconds)
        return self._result(response, started, attempts, parsed=parsed)
