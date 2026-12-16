import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuthActionToken, RefreshToken, User
from app.models.enums import TokenPurpose


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email.lower()))
        return result.scalar_one_or_none()

    async def add(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user

    # Refresh tokens
    async def add_refresh_token(self, token: RefreshToken) -> RefreshToken:
        self.session.add(token)
        await self.session.flush()
        return token

    async def get_refresh_token_for_update(self, token_hash: str) -> RefreshToken | None:
        result = await self.session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update())
        return result.scalar_one_or_none()

    async def revoke_family(self, family_id: uuid.UUID) -> None:
        await self.session.execute(
            update(RefreshToken).where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC)))

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC)))

    # Email verification / password reset tokens
    async def add_action_token(self, token: AuthActionToken) -> None:
        self.session.add(token)
        await self.session.flush()

    async def get_action_token_for_update(self, token_hash: str, purpose: TokenPurpose) -> AuthActionToken | None:
        result = await self.session.execute(
            select(AuthActionToken)
            .where(AuthActionToken.token_hash == token_hash, AuthActionToken.purpose == purpose)
            .with_for_update())
        return result.scalar_one_or_none()

    async def invalidate_action_tokens(self, user_id: uuid.UUID, purpose: TokenPurpose) -> None:
        await self.session.execute(
            update(AuthActionToken)
            .where(AuthActionToken.user_id == user_id, AuthActionToken.purpose == purpose,
                   AuthActionToken.used_at.is_(None))
            .values(used_at=datetime.now(UTC)))
