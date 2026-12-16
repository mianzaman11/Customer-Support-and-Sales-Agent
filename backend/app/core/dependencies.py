"""FastAPI dependencies: authentication, CSRF, organization context and permissions.

Organization access is never taken on trust: the organization ID comes from the
X-Organization-ID header, and the backend checks the caller's membership and role
before any tenant data is touched.
"""

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cookies import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER
from app.core.exceptions import AppError, AuthenticationError, PermissionDeniedError
from app.core.permissions import Permission, has_permission
from app.core.security import constant_time_equals, decode_access_token
from app.db.session import TENANT_KEY, get_db
from app.models import Membership, User
from app.models.enums import Role
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository

DbSession = Annotated[AsyncSession, Depends(get_db)]
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def verify_csrf(request: Request) -> None:
    """Double-submit check for cookie-authenticated, state-changing requests."""
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not constant_time_equals(cookie, header):
        raise PermissionDeniedError("Missing or invalid CSRF token", code="csrf_failed")


def _extract_token(request: Request) -> tuple[str | None, bool]:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip(), False
    return request.cookies.get(ACCESS_COOKIE), True


async def get_current_user(request: Request, db: DbSession) -> User:
    token, from_cookie = _extract_token(request)
    if not token:
        raise AuthenticationError("Not authenticated", code="not_authenticated")
    payload = decode_access_token(token)
    if from_cookie:
        verify_csrf(request)
    try:
        user_id = uuid.UUID(payload["sub"])
    except ValueError as exc:
        raise AuthenticationError("Invalid access token") from exc
    user = await UserRepository(db).get(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Not authenticated", code="not_authenticated")
    request.state.user_id = str(user.id)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass(frozen=True)
class OrgContext:
    user: User
    organization_id: uuid.UUID
    role: Role
    membership: Membership

    def can(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)


async def set_tenant(db: AsyncSession, org_id: uuid.UUID) -> None:
    """Scope this database session to one organization for Row-Level Security policies.
    Applied now and at the start of every later transaction of this session."""
    db.info[TENANT_KEY] = org_id
    await db.execute(text("SELECT set_config('app.current_org_id', :org, true)"), {"org": str(org_id)})


async def resolve_org_context(user: User, db: AsyncSession, org_id: uuid.UUID | None) -> OrgContext:
    repo = OrganizationRepository(db)
    membership: Membership | None
    if org_id is not None:
        membership = await repo.get_membership(user.id, org_id)
    else:
        memberships = await repo.list_user_memberships(user.id)
        if len(memberships) > 1:
            raise AppError("Select an organization with the X-Organization-ID header",
                           code="organization_required")
        membership = memberships[0] if memberships else None
    if membership is None:
        # Same response whether the org exists or not, so IDs cannot be probed.
        raise PermissionDeniedError("You do not have access to this organization", code="not_a_member")
    await set_tenant(db, membership.organization_id)
    return OrgContext(user=user, organization_id=membership.organization_id, role=membership.role,
                      membership=membership)


async def get_org_context(
    user: CurrentUser,
    db: DbSession,
    x_organization_id: Annotated[str | None, Header()] = None,
) -> OrgContext:
    """Organization from the X-Organization-ID header (or the user's only organization)."""
    org_id = None
    if x_organization_id:
        try:
            org_id = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise AppError("Invalid X-Organization-ID header", code="invalid_organization") from exc
    return await resolve_org_context(user, db, org_id)


async def get_path_org_context(organization_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OrgContext:
    """Organization from the /organizations/{organization_id} path."""
    return await resolve_org_context(user, db, organization_id)


OrgCtx = Annotated[OrgContext, Depends(get_org_context)]
PathOrgCtx = Annotated[OrgContext, Depends(get_path_org_context)]


def _check(ctx: OrgContext, permission: Permission) -> OrgContext:
    if not ctx.can(permission):
        raise PermissionDeniedError(f"Your role cannot perform this action ({permission})")
    return ctx


def require(permission: Permission) -> Callable[..., Coroutine[Any, Any, OrgContext]]:
    async def checker(ctx: OrgCtx) -> OrgContext:
        return _check(ctx, permission)

    return checker


def require_on_path(permission: Permission) -> Callable[..., Coroutine[Any, Any, OrgContext]]:
    async def checker(ctx: PathOrgCtx) -> OrgContext:
        return _check(ctx, permission)

    return checker


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
