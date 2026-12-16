"""Async engine and session factory.

Request handlers get a session through the `get_db` dependency. Services own transaction
boundaries: they group related writes and commit once, and any exception rolls the whole
unit back.
"""

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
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
        # Pooled connections may carry the tenant of a previous request: clear it first.
        await session.execute(text("SELECT set_config('app.current_org_id', '', false)"))
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
