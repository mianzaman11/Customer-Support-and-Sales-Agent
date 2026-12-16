from types import SimpleNamespace

import grpc
import pytest
from pydantic import BaseModel

from app.core.config import settings
from app.llm.base import ChatMessage, LLMAuthError, LLMNotConfiguredError, LLMTimeoutError, LLMUnavailableError
from app.services import grok_service
from app.services.grok_service import GrokService, estimate_cost


def rpc_error(code: grpc.StatusCode) -> grpc.aio.AioRpcError:
    return grpc.aio.AioRpcError(code, grpc.aio.Metadata(), grpc.aio.Metadata(), details="boom")


class FakeChat:
    def __init__(self, outcomes):
        self.outcomes = outcomes

    async def sample(self):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    async def parse(self, shape):
        resp = await self.sample()
        return resp, shape.model_validate_json(resp.content)


class FakeClient:
    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.created = []
        self.chat = self

    def create(self, **kwargs):
        self.created.append(kwargs)
        return FakeChat(self.outcomes)


def response(content="Hello", prompt=12, completion=5, cost=None):
    return SimpleNamespace(content=content, usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion),
                           cost_usd=cost)


MESSAGES = [ChatMessage("system", "Be brief."), ChatMessage("user", "Hi")]


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_):
        return None

    monkeypatch.setattr(grok_service.asyncio, "sleep", instant)


async def test_complete_returns_content_and_usage():
    client = FakeClient([response(cost=0.0012)])
    result = await GrokService(api_key="k", model="grok-test", client=client).complete(MESSAGES)
    assert result.content == "Hello"
    assert (result.prompt_tokens, result.completion_tokens, result.cost_usd) == (12, 5, 0.0012)
    assert client.created[0]["model"] == "grok-test"
    assert len(client.created[0]["messages"]) == 2


async def test_retries_temporary_errors_then_succeeds():
    client = FakeClient([rpc_error(grpc.StatusCode.UNAVAILABLE), rpc_error(grpc.StatusCode.RESOURCE_EXHAUSTED),
                         response()])
    result = await GrokService(api_key="k", client=client).complete(MESSAGES)
    assert result.attempts == 3


async def test_permanent_error_is_not_retried():
    client = FakeClient([rpc_error(grpc.StatusCode.UNAUTHENTICATED), response()])
    with pytest.raises(LLMAuthError):
        await GrokService(api_key="k", client=client).complete(MESSAGES)
    assert len(client.created) == 1


async def test_gives_up_after_max_retries():
    outcomes = [rpc_error(grpc.StatusCode.UNAVAILABLE) for _ in range(settings.grok_max_retries + 1)]
    client = FakeClient(outcomes)
    with pytest.raises(LLMUnavailableError):
        await GrokService(api_key="k", client=client).complete(MESSAGES)
    assert len(client.created) == settings.grok_max_retries + 1


async def test_deadline_maps_to_timeout():
    client = FakeClient([rpc_error(grpc.StatusCode.DEADLINE_EXCEEDED)] * (settings.grok_max_retries + 1))
    with pytest.raises(LLMTimeoutError):
        await GrokService(api_key="k", client=client).complete(MESSAGES)


async def test_structured_output():
    class Out(BaseModel):
        intent: str

    client = FakeClient([response(content='{"intent": "buy"}')])
    result = await GrokService(api_key="k", client=client).complete_structured(MESSAGES, Out)
    assert result.parsed.intent == "buy"


async def test_missing_key_raises_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "grok_api_key", None)
    with pytest.raises(LLMNotConfiguredError):
        await GrokService(api_key=None).complete(MESSAGES)


def test_cost_estimate(monkeypatch):
    monkeypatch.setattr(settings, "grok_input_cost_per_million", 2.0)
    monkeypatch.setattr(settings, "grok_output_cost_per_million", 10.0)
    assert estimate_cost(1_000_000, 100_000) == 3.0
    monkeypatch.setattr(settings, "grok_input_cost_per_million", None)
    assert estimate_cost(10, 10) is None
