from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.core.security import hash_password, verify_password
from app.models import RefreshToken, User
from tests.helpers import PASSWORD, last_token_for, login, register


async def test_password_hashing_uses_argon2id():
    hashed = hash_password("abc12345")
    assert hashed.startswith("$argon2id$")
    assert verify_password("abc12345", hashed)
    assert not verify_password("wrong", hashed)


async def test_register_creates_user_org_owner_and_sets_cookies(client, db):
    data = await register(client, "owner@example.com", org="Acme Shop")
    assert data["user"]["email"] == "owner@example.com"
    assert data["memberships"][0]["role"] == "owner"
    assert data["memberships"][0]["organization_slug"] == "acme-shop"
    assert "access_token" in client.cookies and "csrf_token" in client.cookies
    user = (await db.execute(select(User).where(User.email == "owner@example.com"))).scalar_one()
    assert user.password_hash != PASSWORD and user.password_hash.startswith("$argon2id$")


async def test_register_rejects_duplicate_email_and_weak_password(client):
    await register(client, "dup@example.com")
    resp = await client.post("/api/v1/auth/register", json={
        "email": "dup@example.com", "password": PASSWORD, "full_name": "X", "organization_name": "Org"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "email_taken"
    resp = await client.post("/api/v1/auth/register", json={
        "email": "weak@example.com", "password": "password", "full_name": "X", "organization_name": "Org"})
    assert resp.status_code == 422


async def test_login_and_me(client_factory):
    c1 = await client_factory()
    await register(c1, "me@example.com")
    c2 = await client_factory()
    await login(c2, "me@example.com")
    resp = await c2.get("/api/v1/auth/me")
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "me@example.com"


async def test_bearer_token_works_and_bad_token_rejected(client, client_factory):
    await register(client)
    token = client.cookies.get("access_token")
    other = await client_factory()
    assert (await other.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})).status_code == 200
    bad = await other.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert bad.status_code == 401


async def test_me_requires_auth(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "not_authenticated"


async def test_cookie_auth_requires_csrf_for_writes(client):
    await register(client)
    client.headers.pop("X-CSRF-Token")
    resp = await client.post("/api/v1/auth/change-password",
                             json={"current_password": PASSWORD, "new_password": "An0therPass!"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "csrf_failed"


async def test_wrong_password_and_lockout(client_factory):
    c = await client_factory()
    await register(c, "lock@example.com")
    attacker = await client_factory()
    for _ in range(5):
        resp = await attacker.post("/api/v1/auth/login", json={"email": "lock@example.com", "password": "nope1234"})
        assert resp.status_code == 401
    resp = await attacker.post("/api/v1/auth/login", json={"email": "lock@example.com", "password": PASSWORD})
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "account_locked"


async def test_login_rate_limit_per_ip(client):
    statuses = []
    for i in range(12):
        resp = await client.post("/api/v1/auth/login", json={"email": f"x{i}@example.com", "password": "nope1234"})
        statuses.append(resp.status_code)
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


async def test_refresh_rotation_and_reuse_detection(client, db):
    await register(client, "rot@example.com")
    old_refresh = client.cookies.get("refresh_token", path="/api/v1/auth")
    resp = await client.post("/api/v1/auth/refresh")
    assert resp.status_code == 200, resp.text
    client.headers["X-CSRF-Token"] = resp.json()["csrf_token"]
    new_refresh = client.cookies.get("refresh_token", path="/api/v1/auth")
    assert new_refresh and new_refresh != old_refresh

    # Replay the old (rotated) token: the whole family is revoked.
    client.cookies.set("refresh_token", old_refresh, domain="test.local", path="/api/v1/auth")
    replay = await client.post("/api/v1/auth/refresh", cookies={"refresh_token": old_refresh})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "refresh_token_reused"
    tokens = (await db.execute(select(RefreshToken))).scalars().all()
    assert tokens and all(t.revoked_at is not None for t in tokens)


async def test_expired_refresh_token_rejected(client, db):
    await register(client)
    await db.execute(update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    await db.commit()
    resp = await client.post("/api/v1/auth/refresh")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "refresh_token_expired"


async def test_logout_revokes_refresh_token(client):
    await register(client)
    refresh = client.cookies.get("refresh_token", path="/api/v1/auth")
    csrf = client.headers["X-CSRF-Token"]
    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    resp = await client.post("/api/v1/auth/refresh", cookies={"refresh_token": refresh, "csrf_token": csrf})
    assert resp.status_code == 401


async def test_change_password_revokes_sessions(client_factory):
    c = await client_factory()
    await register(c, "chg@example.com")
    resp = await c.post("/api/v1/auth/change-password",
                        json={"current_password": PASSWORD, "new_password": "N3wPassword!"})
    assert resp.status_code == 200
    other = await client_factory()
    assert (await other.post("/api/v1/auth/login",
                             json={"email": "chg@example.com", "password": PASSWORD})).status_code == 401
    await login(other, "chg@example.com", "N3wPassword!")


async def test_forgot_and_reset_password(client_factory):
    c = await client_factory()
    await register(c, "reset@example.com")
    anon = await client_factory()
    resp = await anon.post("/api/v1/auth/forgot-password", json={"email": "reset@example.com"})
    assert resp.status_code == 202
    unknown = await anon.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 202 and unknown.json() == resp.json()
    token = last_token_for("reset@example.com", "reset-password")
    ok = await anon.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "Brand2New!"})
    assert ok.status_code == 200
    again = await anon.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "Brand3New!"})
    assert again.status_code == 422
    await login(anon, "reset@example.com", "Brand2New!")


async def test_email_verification(client, db):
    await register(client, "verify@example.com")
    token = last_token_for("verify@example.com", "verify-email")
    resp = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 200
    me = await client.get("/api/v1/auth/me")
    assert me.json()["user"]["is_verified"] is True
    assert (await client.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 422


async def test_registration_is_atomic(client, db, monkeypatch):
    from app.services import auth_service

    async def boom(self, user, name):
        raise RuntimeError("org creation failed")

    monkeypatch.setattr(auth_service.AuthService, "create_organization_with_owner", boom)
    resp = await client.post("/api/v1/auth/register", json={
        "email": "atomic@example.com", "password": PASSWORD, "full_name": "A", "organization_name": "Org"})
    assert resp.status_code == 500
    assert (await db.execute(select(User).where(User.email == "atomic@example.com"))).scalar_one_or_none() is None
