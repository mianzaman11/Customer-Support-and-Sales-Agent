"""Database sessions for Celery tasks. Each task runs its own event loop, so it gets its own
NullPool engine instead of sharing the API's pooled connections."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import build_engine


@asynccontextmanager
async def worker_session() -> AsyncIterator[AsyncSession]:
    engine = build_engine(null_pool=True)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            yield session
    finally:
        await engine.dispose()
