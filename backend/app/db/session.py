"""Async engine and session factory.

Request handlers get a session through the `get_db` dependency. Services own transaction
boundaries: they group related writes and commit once, and any exception rolls the whole
unit back.
"""

from collections.abc import AsyncIterator

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import settings


def build_engine(url: str | None = None, *, null_pool: bool = False) -> AsyncEngine:
    kwargs: dict = {"pool_pre_ping": True}
    if null_pool:
        kwargs["poolclass"] = NullPool
    else:
        kwargs.update(pool_size=settings.db_pool_size, max_overflow=settings.db_max_overflow)
    return create_async_engine(url or settings.database_url, **kwargs)


engine = build_engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


TENANT_KEY = "tenant_org_id"


@event.listens_for(Session, "after_begin")
def _apply_tenant(session: Session, _transaction, connection) -> None:
    """Every transaction starts by setting app.current_org_id for Row-Level Security.

    The setting is transaction-local, so it can never leak to another request through the
    connection pool, and it is re-applied after each commit even if the session picks up a
    different pooled connection.
    """
    org_id = session.info.get(TENANT_KEY)
    connection.execute(text("SELECT set_config('app.current_org_id', :org, true)"),
                       {"org": str(org_id) if org_id else ""})
