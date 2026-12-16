import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.dependencies import CurrentUser, DbSession, OrgContext, PathOrgCtx, require_on_path
from app.core.exceptions import PermissionDeniedError
from app.core.permissions import Permission
from app.schemas.organization import (
    InvitationAccept,
    InvitationCreate,
    InvitationOut,
    MemberOut,
    MemberUpdate,
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
    OrganizationWithRole,
)
from app.services.tenant_service import TenantService

router = APIRouter(prefix="/organizations", tags=["organizations"])

CanUpdateOrg = Annotated[OrgContext, Depends(require_on_path(Permission.ORG_UPDATE))]
CanReadMembers = Annotated[OrgContext, Depends(require_on_path(Permission.MEMBERS_READ))]
CanManageMembers = Annotated[OrgContext, Depends(require_on_path(Permission.MEMBERS_MANAGE))]


def _member_out(m) -> MemberOut:
    return MemberOut(id=m.id, user_id=m.user_id, email=m.user.email, full_name=m.user.full_name, role=m.role,
                     joined_at=m.created_at)


@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
async def create_organization(body: OrganizationCreate, user: CurrentUser, db: DbSession) -> OrganizationOut:
    org = await TenantService(db).create_organization(user, body.name)
    return OrganizationOut.model_validate(org)


@router.get("", response_model=list[OrganizationWithRole])
async def list_organizations(user: CurrentUser, db: DbSession) -> list[OrganizationWithRole]:
    memberships = await TenantService(db).list_for_user(user)
    return [OrganizationWithRole(**OrganizationOut.model_validate(m.organization).model_dump(), role=m.role)
            for m in memberships]


@router.post("/invitations/accept", response_model=OrganizationWithRole)
async def accept_invitation(body: InvitationAccept, user: CurrentUser, db: DbSession) -> OrganizationWithRole:
    service = TenantService(db)
    membership = await service.accept_invitation(user, body.token)
    org = await service.repo.get(membership.organization_id)
    return OrganizationWithRole(**OrganizationOut.model_validate(org).model_dump(), role=membership.role)


@router.get("/{organization_id}", response_model=OrganizationWithRole)
async def get_organization(organization_id: uuid.UUID, db: DbSession,
                           ctx: PathOrgCtx) -> OrganizationWithRole:
    org = await TenantService(db).get(ctx)
    return OrganizationWithRole(**OrganizationOut.model_validate(org).model_dump(), role=ctx.role)


@router.patch("/{organization_id}", response_model=OrganizationOut)
async def update_organization(organization_id: uuid.UUID, body: OrganizationUpdate, db: DbSession,
                              ctx: CanUpdateOrg) -> OrganizationOut:
    org = await TenantService(db).update(ctx, name=body.name, website=str(body.website) if body.website else None,
                                         fields_set=body.model_fields_set)
    return OrganizationOut.model_validate(org)


@router.get("/{organization_id}/members", response_model=list[MemberOut])
async def list_members(organization_id: uuid.UUID, db: DbSession,
                       ctx: CanReadMembers) -> list[MemberOut]:
    return [_member_out(m) for m in await TenantService(db).list_members(ctx)]


@router.patch("/{organization_id}/members/{member_id}", response_model=MemberOut)
async def update_member(organization_id: uuid.UUID, member_id: uuid.UUID, body: MemberUpdate, db: DbSession,
                        ctx: CanManageMembers) -> MemberOut:
    member = await TenantService(db).update_member_role(ctx, member_id, body.role)
    return _member_out(member)


@router.delete("/{organization_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(organization_id: uuid.UUID, member_id: uuid.UUID, db: DbSession,
                        ctx: PathOrgCtx) -> Response:
    if ctx.membership.id != member_id and not ctx.can(Permission.MEMBERS_MANAGE):
        raise PermissionDeniedError("Your role cannot remove members")
    await TenantService(db).remove_member(ctx, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{organization_id}/invitations", response_model=list[InvitationOut])
async def list_invitations(organization_id: uuid.UUID, db: DbSession,
                           ctx: CanManageMembers
                           ) -> list[InvitationOut]:
    return [InvitationOut.model_validate(i) for i in await TenantService(db).list_invitations(ctx)]


@router.post("/{organization_id}/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED)
async def invite(organization_id: uuid.UUID, body: InvitationCreate, db: DbSession,
                 ctx: CanManageMembers) -> InvitationOut:
    return InvitationOut.model_validate(await TenantService(db).invite(ctx, body.email, body.role))


@router.delete("/{organization_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(organization_id: uuid.UUID, invitation_id: uuid.UUID, db: DbSession,
                            ctx: CanManageMembers) -> Response:
    await TenantService(db).revoke_invitation(ctx, invitation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
