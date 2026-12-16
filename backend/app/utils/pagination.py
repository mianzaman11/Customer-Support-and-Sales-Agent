"""Limit/offset pagination, sorting with an allow-list, and date-range filters."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Query
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationFailedError


@dataclass
class PageParams:
    limit: int
    offset: int
    sort: str | None
    date_from: datetime | None
    date_to: datetime | None


def page_params(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    sort: Annotated[str | None, Query(max_length=40, description="Field name, prefix with - for descending")] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> PageParams:
    if date_from and date_to and date_from > date_to:
        raise ValidationFailedError("date_from must be before date_to")
    return PageParams(limit, offset, sort, date_from, date_to)


def apply_sort(stmt: Select, sort: str | None, allowed: dict[str, Any], default: Any) -> Select:
    if not sort:
        return stmt.order_by(default)
    desc = sort.startswith("-")
    key = sort.lstrip("-")
    if key not in allowed:
        raise ValidationFailedError(f"Cannot sort by '{key}'", details={"allowed": sorted(allowed)})
    column = allowed[key]
    return stmt.order_by(column.desc() if desc else column.asc())


def apply_date_range(stmt: Select, column: Any, params: PageParams) -> Select:
    if params.date_from:
        stmt = stmt.where(column >= params.date_from)
    if params.date_to:
        stmt = stmt.where(column <= params.date_to)
    return stmt


async def paginate(session: AsyncSession, stmt: Select, params: PageParams) -> tuple[list[Any], int]:
    """Counts with a subquery and fetches one page; never loads the whole table."""
    total = (await session.execute(select(func.count()).select_from(stmt.order_by(None).subquery()))).scalar_one()
    rows = (await session.execute(stmt.limit(params.limit).offset(params.offset))).scalars().all()
    return list(rows), total
