import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import LLMResult
from app.models import LLMUsage


def record_llm_usage(session: AsyncSession, *, organization_id: uuid.UUID, provider: str, model: str,
                     purpose: str, result: LLMResult | None = None, error_code: str | None = None,
                     latency_ms: int = 0, agent_id: uuid.UUID | None = None,
                     conversation_id: uuid.UUID | None = None) -> LLMUsage:
    """Adds a usage row to the caller's transaction (committed together with the message)."""
    usage = LLMUsage(
        organization_id=organization_id, agent_id=agent_id, conversation_id=conversation_id, provider=provider,
        model=model, purpose=purpose,
        prompt_tokens=result.prompt_tokens if result else 0,
        completion_tokens=result.completion_tokens if result else 0,
        cost_usd=Decimal(str(result.cost_usd)) if result and result.cost_usd is not None else None,
        latency_ms=result.latency_ms if result else latency_ms,
        success=result is not None, error_code=error_code)
    session.add(usage)
    return usage
