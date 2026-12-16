"""Background jobs the dashboard can track (lead CSV exports)."""

import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import OrgContext
from app.core.exceptions import NotFoundError
from app.models import BackgroundJob
from app.models.enums import JobStatus
from app.services.document_service import storage_root


def enqueue_lead_export(job_id: uuid.UUID) -> None:
    from app.workers.export_tasks import export_leads_task

    export_leads_task.delay(str(job_id))


class JobService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_lead_export(self, ctx: OrgContext, filters: dict) -> BackgroundJob:
        job = BackgroundJob(organization_id=ctx.organization_id, requested_by_id=ctx.user.id, kind="lead_export",
                            status=JobStatus.PENDING, params=filters)
        self.session.add(job)
        await self.session.commit()
        enqueue_lead_export(job.id)
        return job

    async def get(self, ctx: OrgContext, job_id: uuid.UUID) -> BackgroundJob:
        job = (await self.session.execute(select(BackgroundJob).where(
            BackgroundJob.id == job_id, BackgroundJob.organization_id == ctx.organization_id))).scalar_one_or_none()
        if job is None:
            raise NotFoundError("Job")
        return job


async def run_lead_export(session: AsyncSession, job_id: uuid.UUID) -> None:
    from app.services.lead_service import csv_rows, lead_filter_query

    job = await session.get(BackgroundJob, job_id)
    if job is None or job.status not in (JobStatus.PENDING, JobStatus.FAILED):
        return
    job.status = JobStatus.RUNNING
    await session.commit()
    relative = f"{job.organization_id}/exports/leads-{job.id}.csv"
    path = storage_root() / relative
    try:
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        stmt = lead_filter_query(job.organization_id, **job.params)
        fh = await asyncio.to_thread(Path(path).open, "w", newline="", encoding="utf-8")
        try:
            batch: list[str] = []
            async for line in csv_rows(session, stmt):
                batch.append(line)
                if len(batch) >= 500:
                    await asyncio.to_thread(fh.write, "".join(batch))
                    batch.clear()
            await asyncio.to_thread(fh.write, "".join(batch))
        finally:
            await asyncio.to_thread(fh.close)
        job.status = JobStatus.COMPLETED
        job.result_path = relative
    except Exception:  # noqa: BLE001
        job.status = JobStatus.FAILED
        job.error_message = "Export failed. Please try again."
        raise
    finally:
        job.completed_at = datetime.now(UTC)
        await session.commit()
