"""Organizations, members and invitations."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import OrgContext
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationFailedError
from app.core.permissions import ROLE_RANK
from app.core.security import generate_token, hash_token
from app.models import Invitation, Membership, Organization, User
from app.models.enums import Role
from app.repositories.organization_repository import OrganizationRepository
from app.services import email_service
from app.services.auth_service import AuthService
from app.services.plan_service import PlanService

INVITATION_TTL = timedelta(days=7)


class TenantService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = OrganizationRepository(session)

    async def create_organization(self, user: User, name: str) -> Organization:
        try:
            org = await AuthService(self.session).create_organization_with_owner(user, name)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return org

    async def list_for_user(self, user: User) -> list[Membership]:
        return await self.repo.list_user_memberships(user.id)

    async def get(self, ctx: OrgContext) -> Organization:
        org = await self.repo.get(ctx.organization_id)
        if org is None:
            raise NotFoundError("Organization")
        return org

    async def update(self, ctx: OrgContext, *, name: str | None, website: str | None,
                     fields_set: set[str]) -> Organization:
        org = await self.get(ctx)
        if "name" in fields_set and name:
            org.name = name
        if "website" in fields_set:
            org.website = website
        await self.session.commit()
        return org

    async def list_members(self, ctx: OrgContext) -> list[Membership]:
        return await self.repo.list_members(ctx.organization_id)

    def _assert_can_manage(self, ctx: OrgContext, target_role: Role) -> None:
        """Admins manage roles below owner; only owners grant or remove owner."""
        if ROLE_RANK[target_role] >= ROLE_RANK[Role.OWNER] and ctx.role != Role.OWNER:
            raise PermissionDeniedError("Only owners can manage owners")
        if ROLE_RANK[target_role] > ROLE_RANK[ctx.role]:
            raise PermissionDeniedError("You cannot grant a role higher than your own")

    async def update_member_role(self, ctx: OrgContext, membership_id: uuid.UUID, role: Role) -> Membership:
        member = await self.repo.get_membership_by_id(ctx.organization_id, membership_id)
        if member is None:
            raise NotFoundError("Member")
        self._assert_can_manage(ctx, member.role)
        self._assert_can_manage(ctx, role)
        if member.role == Role.OWNER and role != Role.OWNER and await self.repo.count_owners(ctx.organization_id) <= 1:
            raise ValidationFailedError("An organization needs at least one owner", code="last_owner")
        member.role = role
        await self.session.commit()
        return member

    async def remove_member(self, ctx: OrgContext, membership_id: uuid.UUID) -> None:
        member = await self.repo.get_membership_by_id(ctx.organization_id, membership_id)
        if member is None:
            raise NotFoundError("Member")
        if member.user_id != ctx.user.id:
            self._assert_can_manage(ctx, member.role)
        if member.role == Role.OWNER and await self.repo.count_owners(ctx.organization_id) <= 1:
            raise ValidationFailedError("An organization needs at least one owner", code="last_owner")
        await self.session.delete(member)
        await self.session.commit()

    async def invite(self, ctx: OrgContext, email: str, role: Role) -> Invitation:
        self._assert_can_manage(ctx, role)
        email = email.lower()
        existing_user = await self.repo.get_user_by_email(email)
        if existing_user and await self.repo.get_membership(existing_user.id, ctx.organization_id):
            raise ConflictError("This person is already a member", code="already_member")
        await PlanService(self.session).check_team_members(ctx.organization_id)
        raw = generate_token()
        invitation = await self.repo.add_invitation(Invitation(
            organization_id=ctx.organization_id, email=email, role=role, token_hash=hash_token(raw),
            invited_by_id=ctx.user.id, expires_at=datetime.now(UTC) + INVITATION_TTL))
        org = await self.get(ctx)
        await self.session.commit()
        email_service.send_invitation_email(email, org.name, raw)
        return invitation

    async def list_invitations(self, ctx: OrgContext) -> list[Invitation]:
        return await self.repo.list_pending_invitations(ctx.organization_id)

    async def revoke_invitation(self, ctx: OrgContext, invitation_id: uuid.UUID) -> None:
        invitation = await self.session.get(Invitation, invitation_id)
        if invitation is None or invitation.organization_id != ctx.organization_id or invitation.accepted_at:
            raise NotFoundError("Invitation")
        await self.session.delete(invitation)
        await self.session.commit()

    async def accept_invitation(self, user: User, raw_token: str) -> Membership:
        invitation = await self.repo.get_invitation_by_hash(hash_token(raw_token))
        now = datetime.now(UTC)
        if invitation is None or invitation.accepted_at or invitation.expires_at <= now:
            raise ValidationFailedError("Invalid or expired invitation", code="invalid_token")
        if invitation.email != user.email:
            raise PermissionDeniedError("This invitation was sent to a different email address")
        if await self.repo.get_membership(user.id, invitation.organization_id):
            raise ConflictError("You are already a member", code="already_member")
        await PlanService(self.session).check_team_members(invitation.organization_id)
        membership = await self.repo.add_membership(Membership(
            user_id=user.id, organization_id=invitation.organization_id, role=invitation.role))
        invitation.accepted_at = now
        await self.session.commit()
        return membership
