import asyncio
import uuid

from app.services.job_service import run_lead_export
from app.workers.celery_app import celery_app
from app.workers.db import worker_session


async def _run(job_id: str) -> None:
    async with worker_session() as session:
        await run_lead_export(session, uuid.UUID(job_id))


@celery_app.task(name="exports.leads", acks_late=True)
def export_leads_task(job_id: str) -> None:
    asyncio.run(_run(job_id))
