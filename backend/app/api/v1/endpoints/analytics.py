from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import DbSession, OrgContext, require
from app.core.exceptions import ValidationFailedError
from app.core.permissions import Permission
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])

CanRead = Annotated[OrgContext, Depends(require(Permission.ANALYTICS_READ))]
MAX_RANGE_DAYS = 366


def date_range(date_from: Annotated[date | None, Query()] = None,
               date_to: Annotated[date | None, Query()] = None) -> tuple[date, date]:
    end = date_to or datetime.now(UTC).date()
    start = date_from or end - timedelta(days=29)
    if start > end:
        raise ValidationFailedError("date_from must be before date_to")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ValidationFailedError(f"Range cannot exceed {MAX_RANGE_DAYS} days")
    return start, end


Range = Annotated[tuple[date, date], Depends(date_range)]


@router.get("/overview")
async def overview(ctx: CanRead, db: DbSession, rng: Range) -> dict:
    return await AnalyticsService(db).overview(ctx.organization_id, *rng)


@router.get("/conversations")
async def conversation_series(ctx: CanRead, db: DbSession, rng: Range) -> dict:
    return {"points": await AnalyticsService(db).series(ctx.organization_id, *rng)}


@router.get("/leads")
async def lead_analytics(ctx: CanRead, db: DbSession, rng: Range) -> dict:
    return await AnalyticsService(db).lead_breakdown(ctx.organization_id, *rng)
