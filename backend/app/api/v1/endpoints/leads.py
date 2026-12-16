import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse, StreamingResponse

from app.core.config import settings
from app.core.dependencies import DbSession, OrgContext, require
from app.core.exceptions import AppError
from app.core.permissions import Permission
from app.models import Lead
from app.models.enums import JobStatus, LeadStatus, LeadTemperature
from app.schemas.common import Page
from app.schemas.lead import JobOut, LeadDetail, LeadExportRequest, LeadNoteCreate, LeadNoteOut, LeadOut, LeadUpdate
from app.services.document_service import storage_root
from app.services.job_service import JobService
from app.services.lead_service import LeadService, csv_rows, lead_filter_query
from app.utils.pagination import PageParams, apply_date_range, apply_sort, page_params, paginate

router = APIRouter(tags=["leads"])

CanRead = Annotated[OrgContext, Depends(require(Permission.LEADS_READ))]
CanManage = Annotated[OrgContext, Depends(require(Permission.LEADS_MANAGE))]
CanExport = Annotated[OrgContext, Depends(require(Permission.LEADS_EXPORT))]
Search = Annotated[str | None, Query(max_length=100)]
MinScore = Annotated[int | None, Query(ge=0, le=100)]


@router.get("/leads", response_model=Page[LeadOut])
async def list_leads(ctx: CanRead, db: DbSession, params: Annotated[PageParams, Depends(page_params)],
                     temperature: LeadTemperature | None = None, status_filter: Annotated[
                         LeadStatus | None, Query(alias="status")] = None, agent_id: uuid.UUID | None = None,
                     min_score: MinScore = None, search: Search = None) -> Page[LeadOut]:
    stmt = lead_filter_query(ctx.organization_id, temperature=temperature, status=status_filter, agent_id=agent_id,
                             min_score=min_score, search=search).order_by(None)
    stmt = apply_date_range(stmt, Lead.created_at, params)
    stmt = apply_sort(stmt, params.sort, {"score": Lead.score, "created_at": Lead.created_at,
                                          "updated_at": Lead.updated_at, "name": Lead.name}, Lead.created_at.desc())
    items, total = await paginate(db, stmt, params)
    return Page(items=[LeadOut.model_validate(i) for i in items], total=total, limit=params.limit,
                offset=params.offset)


@router.get("/leads/export", response_class=StreamingResponse)
async def export_leads_csv(ctx: CanExport, db: DbSession, temperature: LeadTemperature | None = None,
                           status_filter: Annotated[LeadStatus | None, Query(alias="status")] = None,
                           agent_id: uuid.UUID | None = None, min_score: MinScore = None,
                           search: Search = None) -> StreamingResponse:
    """Streams a CSV file. For very large exports use POST /leads/exports (background job)."""
    stmt = lead_filter_query(ctx.organization_id, temperature=temperature, status=status_filter, agent_id=agent_id,
                             min_score=min_score, search=search)
    filename = f"leads-{datetime.now(UTC):%Y%m%d-%H%M}.csv"
    return StreamingResponse(csv_rows(db, stmt), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/leads/exports", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
async def start_lead_export(body: LeadExportRequest, ctx: CanExport, db: DbSession) -> JobOut:
    job = await JobService(db).create_lead_export(ctx, body.model_dump(mode="json", exclude_none=True))
    return JobOut.model_validate(job)


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(job_id: uuid.UUID, ctx: CanRead, db: DbSession) -> JobOut:
    job = await JobService(db).get(ctx, job_id)
    out = JobOut.model_validate(job)
    if job.status == JobStatus.COMPLETED:
        out.download_url = f"{settings.api_v1_prefix}/jobs/{job.id}/download"
    return out


@router.get("/jobs/{job_id}/download", response_class=FileResponse)
async def download_job(job_id: uuid.UUID, ctx: CanExport, db: DbSession) -> FileResponse:
    job = await JobService(db).get(ctx, job_id)
    if job.status != JobStatus.COMPLETED or not job.result_path:
        raise AppError("The export is not ready yet", code="job_not_ready")
    return FileResponse(storage_root() / job.result_path, media_type="text/csv",
                        filename=f"leads-{job.created_at:%Y%m%d-%H%M}.csv")


@router.get("/leads/{lead_id}", response_model=LeadDetail)
async def get_lead(lead_id: uuid.UUID, ctx: CanRead, db: DbSession) -> LeadDetail:
    service = LeadService(db)
    lead = await service.get(ctx, lead_id)
    notes = await service.notes(ctx, lead_id)
    return LeadDetail(**LeadOut.model_validate(lead).model_dump(),
                      notes=[LeadNoteOut.model_validate(n) for n in notes])


@router.patch("/leads/{lead_id}", response_model=LeadOut)
async def update_lead(lead_id: uuid.UUID, body: LeadUpdate, ctx: CanManage, db: DbSession) -> LeadOut:
    lead = await LeadService(db).update(ctx, lead_id, body.model_dump(exclude_unset=True))
    return LeadOut.model_validate(lead)


@router.post("/leads/{lead_id}/notes", response_model=LeadNoteOut, status_code=status.HTTP_201_CREATED)
async def add_lead_note(lead_id: uuid.UUID, body: LeadNoteCreate, ctx: CanManage, db: DbSession) -> LeadNoteOut:
    return LeadNoteOut.model_validate(await LeadService(db).add_note(ctx, lead_id, body.body))
