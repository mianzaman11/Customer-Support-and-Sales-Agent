"""Auth cookies. Access and refresh tokens live in HttpOnly cookies that scripts cannot read.
A readable `csrf_token` cookie pairs with the X-CSRF-Token header (double-submit pattern)."""

from datetime import datetime

from fastapi import Response

from app.core.config import settings
from app.core.security import generate_token

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
REFRESH_PATH = f"{settings.api_v1_prefix}/auth"


def _common() -> dict:
    return {"secure": settings.cookie_secure, "samesite": settings.cookie_samesite,
            "domain": settings.cookie_domain}


def set_auth_cookies(response: Response, *, access_token: str, access_expires: datetime,
                     refresh_token: str, refresh_expires: datetime) -> str:
    csrf = generate_token(24)
    response.set_cookie(ACCESS_COOKIE, access_token, httponly=True, path="/", expires=access_expires,
                        **_common())
    response.set_cookie(REFRESH_COOKIE, refresh_token, httponly=True, path=REFRESH_PATH,
                        expires=refresh_expires, **_common())
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, path="/", expires=refresh_expires, **_common())
    return csrf


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/", domain=settings.cookie_domain)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, domain=settings.cookie_domain)
    response.delete_cookie(CSRF_COOKIE, path="/", domain=settings.cookie_domain)
