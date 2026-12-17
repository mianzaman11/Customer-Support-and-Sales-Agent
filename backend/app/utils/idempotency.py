"""Idempotency keys stored in PostgreSQL.

A client sends `Idempotency-Key: <uuid>` with a request that must not run twice (sending a chat
message, processing a webhook). The first request inserts a row with a UNIQUE (scope, key)
constraint, so concurrent duplicates cannot both win:

- same key, same payload, finished      -> the stored response is returned, nothing runs again
- same key, same payload, still running  -> 409 request_in_progress
- same key, different payload           -> 422 idempotency_key_reused
- the handler fails                      -> the row is removed so the client can retry

Records expire after IDEMPOTENCY_TTL_HOURS and are purged by a periodic task.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError, ValidationFailedError
from app.db.session import SessionLocal
from app.models import IdempotencyRecord
from app.models.enums import IdempotencyStatus

MAX_KEY_LENGTH = 255


def request_fingerprint(payload: Any) -> str:
    if isinstance(payload, BaseModel):
        payload = payload.model_dump(mode="json")
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


async def _claim(scope: str, key: str, fingerprint: str) -> IdempotencyRecord | None:
    """Insert the record. Returns None if we own it, otherwise the existing record."""
    now = datetime.now(UTC)
    async with SessionLocal() as session:
        await session.execute(delete(IdempotencyRecord).where(
            IdempotencyRecord.scope == scope, IdempotencyRecord.key == key, IdempotencyRecord.expires_at < now))
        stmt = (insert(IdempotencyRecord)
                .values(scope=scope, key=key, request_hash=fingerprint, status=IdempotencyStatus.PROCESSING,
                        expires_at=now + timedelta(hours=settings.idempotency_ttl_hours))
                .on_conflict_do_nothing(index_elements=["scope", "key"])
                .returning(IdempotencyRecord.id))
        inserted = (await session.execute(stmt)).scalar_one_or_none()
        await session.commit()
        if inserted is not None:
            return None
        return (await session.execute(select(IdempotencyRecord).where(
            IdempotencyRecord.scope == scope, IdempotencyRecord.key == key))).scalar_one()


async def run_idempotent(scope: str, key: str | None, payload: Any,
                         handler: Callable[[], Awaitable[BaseModel]]) -> tuple[dict, bool]:
    """Run `handler` at most once per (scope, key). Returns (response body, replayed?)."""
    if not key:
        return (await handler()).model_dump(mode="json"), False
    if len(key) > MAX_KEY_LENGTH:
        raise ValidationFailedError("Idempotency-Key is too long")
    fingerprint = request_fingerprint(payload)
    existing = await _claim(scope, key, fingerprint)
    if existing is not None:
        if existing.request_hash != fingerprint:
            raise ValidationFailedError("This Idempotency-Key was already used with a different request",
                                        code="idempotency_key_reused")
        if existing.status == IdempotencyStatus.COMPLETED and existing.response_body is not None:
            return existing.response_body, True
        raise ConflictError("A request with this Idempotency-Key is still being processed",
                            code="request_in_progress")
    try:
        body = (await handler()).model_dump(mode="json")
    except Exception:
        async with SessionLocal() as session:
            await session.execute(delete(IdempotencyRecord).where(
                IdempotencyRecord.scope == scope, IdempotencyRecord.key == key))
            await session.commit()
        raise
    async with SessionLocal() as session:
        await session.execute(update(IdempotencyRecord)
                              .where(IdempotencyRecord.scope == scope, IdempotencyRecord.key == key)
                              .values(status=IdempotencyStatus.COMPLETED, response_status=200, response_body=body))
        await session.commit()
    return body, False


async def purge_expired(session: AsyncSession) -> int:
    result = await session.execute(delete(IdempotencyRecord).where(IdempotencyRecord.expires_at < datetime.now(UTC)))
    await session.commit()
    return result.rowcount or 0
