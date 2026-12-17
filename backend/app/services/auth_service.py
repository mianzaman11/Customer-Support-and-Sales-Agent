"""Authentication use cases: registration, login, token rotation, password flows."""

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError, ValidationFailedError
from app.core.logging import get_logger
from app.core.rate_limit import clear_failed_logins, ensure_not_locked, record_failed_login
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.models import AuthActionToken, Membership, Organization, RefreshToken, Subscription, User
from app.models.enums import PlanCode, Role, SubscriptionStatus, TokenPurpose
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository
from app.services import email_service

logger = get_logger(__name__)


@dataclass
class IssuedTokens:
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:60] or "org"


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.users = UserRepository(session)
        self.orgs = OrganizationRepository(session)

    async def unique_slug(self, name: str) -> str:
        base = slugify(name)
        slug = base
        while await self.orgs.slug_exists(slug):
            slug = f"{base}-{uuid.uuid4().hex[:6]}"
        return slug

    async def create_organization_with_owner(self, user: User, name: str) -> Organization:
        """Organization, owner membership and free subscription are created together; the caller's
        transaction commits or rolls back all three."""
        org = await self.orgs.add(Organization(name=name, slug=await self.unique_slug(name)))
        await self.orgs.add_membership(Membership(user_id=user.id, organization_id=org.id, role=Role.OWNER))
        self.session.add(Subscription(organization_id=org.id, plan=PlanCode.FREE,
                                      status=SubscriptionStatus.ACTIVE, provider="none"))
        await self.session.flush()
        return org

    async def register(self, *, email: str, password: str, full_name: str, organization_name: str) -> User:
        email = email.lower()
        if await self.users.get_by_email(email):
            raise ConflictError("An account with this email already exists", code="email_taken")
        try:
            user = await self.users.add(User(email=email, full_name=full_name.strip(),
                                             password_hash=hash_password(password)))
            await self.create_organization_with_owner(user, organization_name.strip())
            token = await self._create_action_token(user, TokenPurpose.VERIFY_EMAIL,
                                                    timedelta(hours=settings.email_token_expire_hours))
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        email_service.send_verification_email(user.email, token)
        logger.info("user registered", extra={"user_id": str(user.id)})
        return user

    async def authenticate(self, email: str, password: str) -> User:
        email = email.lower()
        await ensure_not_locked(email)
        user = await self.users.get_by_email(email)
        if user is None:
            verify_password(password, DUMMY_PASSWORD_HASH)
            await record_failed_login(email)
            raise AuthenticationError("Invalid email or password", code="invalid_credentials")
        if not verify_password(password, user.password_hash):
            await record_failed_login(email)
            raise AuthenticationError("Invalid email or password", code="invalid_credentials")
        if not user.is_active:
            raise AuthenticationError("This account is disabled", code="account_disabled")
        await clear_failed_logins(email)
        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.last_login_at = datetime.now(UTC)
        return user

    async def issue_tokens(self, user: User, *, family_id: uuid.UUID | None = None,
                           user_agent: str | None = None) -> tuple[IssuedTokens, RefreshToken]:
        access, access_exp = create_access_token(user.id)
        raw_refresh = generate_token()
        refresh_exp = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
        record = await self.users.add_refresh_token(RefreshToken(
            user_id=user.id, token_hash=hash_token(raw_refresh), family_id=family_id or uuid.uuid4(),
            expires_at=refresh_exp, user_agent=(user_agent or "")[:255] or None))
        return IssuedTokens(access, access_exp, raw_refresh, refresh_exp), record

    async def login(self, email: str, password: str, user_agent: str | None = None) -> tuple[User, IssuedTokens]:
        user = await self.authenticate(email, password)
        tokens, _ = await self.issue_tokens(user, user_agent=user_agent)
        await self.session.commit()
        return user, tokens

    async def refresh(self, raw_token: str, user_agent: str | None = None) -> tuple[User, IssuedTokens]:
        """Rotate a refresh token. Reusing a rotated token revokes its whole family."""
        record = await self.users.get_refresh_token_for_update(hash_token(raw_token))
        if record is None:
            raise AuthenticationError("Invalid refresh token", code="invalid_refresh_token")
        now = datetime.now(UTC)
        if record.revoked_at is not None:
            await self.users.revoke_family(record.family_id)
            await self.session.commit()
            logger.warning("refresh token reuse detected", extra={"user_id": str(record.user_id)})
            raise AuthenticationError("Refresh token was already used", code="refresh_token_reused")
        if record.expires_at <= now:
            raise AuthenticationError("Refresh token expired", code="refresh_token_expired")
        user = await self.users.get(record.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid refresh token", code="invalid_refresh_token")
        tokens, new_record = await self.issue_tokens(user, family_id=record.family_id, user_agent=user_agent)
        record.revoked_at = now
        record.replaced_by_id = new_record.id
        await self.session.commit()
        return user, tokens

    async def logout(self, raw_token: str | None) -> None:
        if not raw_token:
            return
        record = await self.users.get_refresh_token_for_update(hash_token(raw_token))
        if record is not None:
            await self.users.revoke_family(record.family_id)
            await self.session.commit()

    async def change_password(self, user: User, current: str, new: str) -> None:
        if not verify_password(current, user.password_hash):
            raise AuthenticationError("Current password is incorrect", code="invalid_credentials")
        if current == new:
            raise ValidationFailedError("New password must be different")
        user.password_hash = hash_password(new)
        await self.users.revoke_all_for_user(user.id)
        await self.session.commit()

    async def forgot_password(self, email: str) -> None:
        """Always succeeds from the caller's view so emails cannot be enumerated."""
        user = await self.users.get_by_email(email)
        if user is None or not user.is_active:
            return
        await self.users.invalidate_action_tokens(user.id, TokenPurpose.RESET_PASSWORD)
        token = await self._create_action_token(user, TokenPurpose.RESET_PASSWORD,
                                                timedelta(minutes=settings.password_reset_expire_minutes))
        await self.session.commit()
        email_service.send_password_reset_email(user.email, token)

    async def reset_password(self, raw_token: str, new_password: str) -> None:
        record = await self._consume_action_token(raw_token, TokenPurpose.RESET_PASSWORD)
        user = await self.users.get(record.user_id)
        if user is None:
            raise ValidationFailedError("Invalid or expired token", code="invalid_token")
        user.password_hash = hash_password(new_password)
        await self.users.revoke_all_for_user(user.id)
        await self.session.commit()
        await clear_failed_logins(user.email)

    async def verify_email(self, raw_token: str) -> User:
        record = await self._consume_action_token(raw_token, TokenPurpose.VERIFY_EMAIL)
        user = await self.users.get(record.user_id)
        if user is None:
            raise ValidationFailedError("Invalid or expired token", code="invalid_token")
        user.is_verified = True
        await self.session.commit()
        return user

    async def resend_verification(self, user: User) -> None:
        if user.is_verified:
            return
        await self.users.invalidate_action_tokens(user.id, TokenPurpose.VERIFY_EMAIL)
        token = await self._create_action_token(user, TokenPurpose.VERIFY_EMAIL,
                                                timedelta(hours=settings.email_token_expire_hours))
        await self.session.commit()
        email_service.send_verification_email(user.email, token)

    async def _create_action_token(self, user: User, purpose: TokenPurpose, ttl: timedelta) -> str:
        raw = generate_token()
        await self.users.add_action_token(AuthActionToken(
            user_id=user.id, purpose=purpose, token_hash=hash_token(raw), expires_at=datetime.now(UTC) + ttl))
        return raw

    async def _consume_action_token(self, raw: str, purpose: TokenPurpose) -> AuthActionToken:
        record = await self.users.get_action_token_for_update(hash_token(raw), purpose)
        now = datetime.now(UTC)
        if record is None or record.used_at is not None or record.expires_at <= now:
            raise ValidationFailedError("Invalid or expired token", code="invalid_token")
        record.used_at = now
        return record
