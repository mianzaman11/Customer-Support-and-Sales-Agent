import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Invitation, Membership, Organization, Subscription, User


class OrganizationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, org_id: uuid.UUID) -> Organization | None:
        return await self.session.get(Organization, org_id)

    async def slug_exists(self, slug: str) -> bool:
        result = await self.session.execute(select(func.count()).where(Organization.slug == slug))
        return result.scalar_one() > 0

    async def add(self, org: Organization) -> Organization:
        self.session.add(org)
        await self.session.flush()
        return org

    async def get_membership(self, user_id: uuid.UUID, org_id: uuid.UUID) -> Membership | None:
        result = await self.session.execute(
            select(Membership).where(Membership.user_id == user_id, Membership.organization_id == org_id))
        return result.scalar_one_or_none()

    async def get_membership_by_id(self, org_id: uuid.UUID, membership_id: uuid.UUID) -> Membership | None:
        result = await self.session.execute(
            select(Membership).options(selectinload(Membership.user))
            .where(Membership.id == membership_id, Membership.organization_id == org_id))
        return result.scalar_one_or_none()

    async def list_user_memberships(self, user_id: uuid.UUID) -> list[Membership]:
        result = await self.session.execute(
            select(Membership).options(selectinload(Membership.organization))
            .where(Membership.user_id == user_id).order_by(Membership.created_at))
        return list(result.scalars())

    async def list_members(self, org_id: uuid.UUID) -> list[Membership]:
        result = await self.session.execute(
            select(Membership).options(selectinload(Membership.user))
            .where(Membership.organization_id == org_id).order_by(Membership.created_at))
        return list(result.scalars())

    async def count_members(self, org_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(Membership).where(Membership.organization_id == org_id))
        return result.scalar_one()

    async def count_owners(self, org_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(Membership)
            .where(Membership.organization_id == org_id, Membership.role == "owner"))
        return result.scalar_one()

    async def add_membership(self, membership: Membership) -> Membership:
        self.session.add(membership)
        await self.session.flush()
        return membership

    async def get_subscription(self, org_id: uuid.UUID) -> Subscription | None:
        result = await self.session.execute(select(Subscription).where(Subscription.organization_id == org_id))
        return result.scalar_one_or_none()

    async def add_invitation(self, invitation: Invitation) -> Invitation:
        self.session.add(invitation)
        await self.session.flush()
        return invitation

    async def get_invitation_by_hash(self, token_hash: str) -> Invitation | None:
        result = await self.session.execute(
            select(Invitation).where(Invitation.token_hash == token_hash).with_for_update())
        return result.scalar_one_or_none()

    async def list_pending_invitations(self, org_id: uuid.UUID) -> list[Invitation]:
        result = await self.session.execute(
            select(Invitation).where(Invitation.organization_id == org_id, Invitation.accepted_at.is_(None))
            .order_by(Invitation.created_at.desc()))
        return list(result.scalars())

    async def get_user_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email.lower()))
        return result.scalar_one_or_none()
