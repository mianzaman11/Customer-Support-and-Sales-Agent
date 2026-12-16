"""Redis-backed rate limiting and login brute-force protection."""

import time

from app.core.config import settings
from app.core.exceptions import RateLimitError
from app.core.redis import get_redis


async def hit(key: str, limit: int, window_seconds: int) -> None:
    """Fixed-window counter. Raises RateLimitError once `limit` is exceeded in the window."""
    redis = get_redis()
    window = int(time.time() // window_seconds)
    redis_key = f"rl:{key}:{window}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(redis_key)
        pipe.expire(redis_key, window_seconds)
        count, _ = await pipe.execute()
    if count > limit:
        retry_after = window_seconds - int(time.time() % window_seconds)
        raise RateLimitError(retry_after=retry_after)


def _fail_key(email: str) -> str:
    return f"login_fail:{email.lower()}"


async def ensure_not_locked(email: str) -> None:
    redis = get_redis()
    attempts = await redis.get(_fail_key(email))
    if attempts and int(attempts) >= settings.login_max_failed_attempts:
        ttl = await redis.ttl(_fail_key(email))
        raise RateLimitError("Too many failed login attempts. Try again later.",
                             retry_after=max(ttl, 1), code="account_locked")


async def record_failed_login(email: str) -> None:
    redis = get_redis()
    key = _fail_key(email)
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, settings.login_lockout_minutes * 60)
        await pipe.execute()


async def clear_failed_logins(email: str) -> None:
    await get_redis().delete(_fail_key(email))
