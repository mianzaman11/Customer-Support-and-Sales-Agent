import asyncio
import uuid

from app.llm.factory import get_embedding_provider
from app.services.document_service import process_document
from app.workers.celery_app import celery_app
from app.workers.db import worker_session


async def _run(document_id: str) -> bool:
    async with worker_session() as session:
        return await process_document(session, uuid.UUID(document_id), get_embedding_provider())


@celery_app.task(name="documents.process", acks_late=True, max_retries=0)
def process_document_task(document_id: str) -> bool:
    return asyncio.run(_run(document_id))
