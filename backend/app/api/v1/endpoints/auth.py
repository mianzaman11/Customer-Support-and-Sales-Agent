from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status

from app.core.config import settings
from app.core.cookies import REFRESH_COOKIE, clear_auth_cookies, set_auth_cookies
from app.core.dependencies import CurrentUser, DbSession, client_ip, verify_csrf
from app.core.exceptions import AuthenticationError
from app.core.rate_limit import hit
from app.repositories.organization_repository import OrganizationRepository
from app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MembershipOut,
    MeResponse,
    RegisterRequest,
    ResetPasswordRequest,
    UserOut,
    VerifyEmailRequest,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService, IssuedTokens

router = APIRouter(prefix="/auth", tags=["auth"])


async def _limit(request: Request, name: str, per_minute: int | None = None) -> None:
    await hit(f"{name}:{client_ip(request)}", per_minute or settings.login_rate_limit_per_minute, 60)


async def build_me(db: DbSession, user) -> MeResponse:
    memberships = await OrganizationRepository(db).list_user_memberships(user.id)
    return MeResponse(
        user=UserOut.model_validate(user),
        memberships=[MembershipOut(organization_id=m.organization_id, organization_name=m.organization.name,
                                   organization_slug=m.organization.slug, role=m.role) for m in memberships])


async def _auth_response(db: DbSession, response: Response, user, tokens: IssuedTokens) -> AuthResponse:
    csrf = set_auth_cookies(response, access_token=tokens.access_token, access_expires=tokens.access_expires_at,
                            refresh_token=tokens.refresh_token, refresh_expires=tokens.refresh_expires_at)
    me = await build_me(db, user)
    return AuthResponse(**me.model_dump(), csrf_token=csrf, access_token_expires_at=tokens.access_expires_at)


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, request: Request, response: Response, db: DbSession) -> AuthResponse:
    await _limit(request, "register")
    service = AuthService(db)
    await service.register(email=body.email, password=body.password, full_name=body.full_name,
                           organization_name=body.organization_name)
    user, tokens = await service.login(body.email, body.password, request.headers.get("user-agent"))
    return await _auth_response(db, response, user, tokens)


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> AuthResponse:
    await _limit(request, "login")
    user, tokens = await AuthService(db).login(body.email, body.password, request.headers.get("user-agent"))
    return await _auth_response(db, response, user, tokens)


@router.post("/refresh", response_model=AuthResponse, dependencies=[Depends(verify_csrf)])
async def refresh(request: Request, response: Response, db: DbSession,
                  refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None) -> AuthResponse:
    await _limit(request, "refresh", 60)
    if not refresh_token:
        raise AuthenticationError("Missing refresh token", code="invalid_refresh_token")
    try:
        user, tokens = await AuthService(db).refresh(refresh_token, request.headers.get("user-agent"))
    except AuthenticationError:
        clear_auth_cookies(response)
        raise
    return await _auth_response(db, response, user, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(verify_csrf)])
async def logout(response: Response, db: DbSession,
                 refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None) -> Response:
    await AuthService(db).logout(refresh_token)
    response.status_code = status.HTTP_204_NO_CONTENT
    clear_auth_cookies(response)
    return response


@router.get("/me", response_model=MeResponse)
async def me(user: CurrentUser, db: DbSession) -> MeResponse:
    return await build_me(db, user)


@router.post("/change-password", response_model=MessageResponse)
async def change_password(body: ChangePasswordRequest, user: CurrentUser, db: DbSession,
                          response: Response) -> MessageResponse:
    await AuthService(db).change_password(user, body.current_password, body.new_password)
    clear_auth_cookies(response)
    return MessageResponse(message="Password changed. Please sign in again.")


@router.post("/forgot-password", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(body: ForgotPasswordRequest, request: Request, db: DbSession) -> MessageResponse:
    await _limit(request, "forgot", 5)
    await AuthService(db).forgot_password(body.email)
    return MessageResponse(message="If an account exists for that email, a reset link has been sent.")


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(body: ResetPasswordRequest, request: Request, db: DbSession) -> MessageResponse:
    await _limit(request, "reset")
    await AuthService(db).reset_password(body.token, body.new_password)
    return MessageResponse(message="Password updated. You can now sign in.")


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(body: VerifyEmailRequest, request: Request, db: DbSession) -> MessageResponse:
    await _limit(request, "verify")
    await AuthService(db).verify_email(body.token)
    return MessageResponse(message="Email verified.")


@router.post("/resend-verification", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED)
async def resend_verification(request: Request, user: CurrentUser, db: DbSession) -> MessageResponse:
    await _limit(request, "resend", 3)
    await AuthService(db).resend_verification(user)
    return MessageResponse(message="Verification email sent if your address is not yet verified.")
