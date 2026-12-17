import asyncio
import uuid

from app.llm.factory import get_llm_provider
from app.services.lead_service import analyze_conversation
from app.workers.celery_app import celery_app
from app.workers.db import worker_session


async def _run(conversation_id: str) -> str | None:
    async with worker_session() as session:
        lead = await analyze_conversation(session, uuid.UUID(conversation_id), get_llm_provider())
        return str(lead.id) if lead else None


@celery_app.task(name="leads.analyze", acks_late=True, autoretry_for=(ConnectionError,), max_retries=3,
                 retry_backoff=True)
def analyze_conversation_task(conversation_id: str) -> str | None:
    return asyncio.run(_run(conversation_id))
