"""Password hashing (Argon2id), JWT access tokens and opaque single-use tokens."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import settings
from app.core.exceptions import AuthenticationError

# Argon2id with the library's RFC 9106 "low memory" defaults (64 MiB, 3 iterations).
_hasher = PasswordHasher()

ACCESS_TOKEN_TYPE = "access"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


# A real hash for a random password: verifying against it when the user does not exist
# keeps login timing the same for known and unknown emails.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(16))


def create_access_token(user_id: uuid.UUID, extra: dict[str, Any] | None = None) -> tuple[str, datetime]:
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": str(user_id), "type": ACCESS_TOKEN_TYPE, "iat": now, "exp": expires,
               "jti": uuid.uuid4().hex, **(extra or {})}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm), expires


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm],
                             options={"require": ["sub", "exp", "iat", "type"]})
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token expired", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid access token") from exc
    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise AuthenticationError("Invalid access token")
    return payload


def generate_token(nbytes: int = 32) -> str:
    """Opaque random token for refresh, reset, verification and invitation links."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Tokens are stored as SHA-256 hashes so a database leak does not expose usable tokens."""
    return hashlib.sha256(token.encode()).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return secrets.compare_digest(a.encode(), b.encode())


VISITOR_TOKEN_TYPE = "visitor"
VISITOR_TOKEN_HOURS = 24


def create_visitor_token(agent_id: uuid.UUID, visitor_id: str) -> tuple[str, datetime]:
    """Token for an anonymous website visitor. It only lets the holder use one agent's chat."""
    now = datetime.now(UTC)
    expires = now + timedelta(hours=VISITOR_TOKEN_HOURS)
    payload = {"sub": visitor_id, "agent": str(agent_id), "type": VISITOR_TOKEN_TYPE, "iat": now, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm), expires


def decode_visitor_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm],
                             options={"require": ["sub", "exp", "agent", "type"]})
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired chat session", code="invalid_visitor_token") from exc
    if payload.get("type") != VISITOR_TOKEN_TYPE:
        raise AuthenticationError("Invalid chat session", code="invalid_visitor_token")
    return payload
