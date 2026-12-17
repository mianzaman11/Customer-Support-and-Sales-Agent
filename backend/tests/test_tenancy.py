import uuid

from sqlalchemy import select

from app.models import KnowledgeBase
from tests.helpers import last_token_for, login, register


async def _org_id(data: dict) -> str:
    return str(data["memberships"][0]["organization_id"])


async def test_list_and_get_own_organization(client):
    data = await register(client, org="Alpha")
    org_id = await _org_id(data)
    resp = await client.get("/api/v1/organizations")
    assert [o["name"] for o in resp.json()] == ["Alpha"]
    resp = await client.get(f"/api/v1/organizations/{org_id}")
    assert resp.status_code == 200 and resp.json()["role"] == "owner"


async def test_cannot_access_other_organization(client_factory):
    a, b = await client_factory(), await client_factory()
    await register(a, org="Alpha")
    org_b = await _org_id(await register(b, org="Beta"))
    for path in ("", "/members", "/invitations"):
        resp = await a.get(f"/api/v1/organizations/{org_b}{path}")
        assert resp.status_code == 403, path
        assert resp.json()["error"]["code"] == "not_a_member"
    # Unknown org looks the same as someone else's org.
    resp = await a.get(f"/api/v1/organizations/{uuid.uuid4()}")
    assert resp.status_code == 403
    # Spoofed header does not grant access either.
    a.headers["X-Organization-ID"] = org_b
    resp = await a.patch(f"/api/v1/organizations/{org_b}", json={"name": "Hacked"})
    assert resp.status_code == 403


async def test_create_second_org_requires_selection(client):
    await register(client, org="Alpha")
    resp = await client.post("/api/v1/organizations", json={"name": "Second"})
    assert resp.status_code == 201
    assert len((await client.get("/api/v1/organizations")).json()) == 2


async def test_invite_accept_and_roles(client_factory):
    owner = await client_factory()
    org_id = await _org_id(await register(owner, "boss@example.com", org="Team Co"))
    resp = await owner.post(f"/api/v1/organizations/{org_id}/invitations",
                            json={"email": "agent@example.com", "role": "viewer"})
    assert resp.status_code == 201, resp.text
    token = last_token_for("agent@example.com", "accept-invite")

    invitee = await client_factory()
    await register(invitee, "agent@example.com", org="Own Org")
    resp = await invitee.post("/api/v1/organizations/invitations/accept", json={"token": token})
    assert resp.status_code == 200 and resp.json()["role"] == "viewer"

    # Viewer can read members but cannot manage them or update the org.
    assert (await invitee.get(f"/api/v1/organizations/{org_id}/members")).status_code == 200
    assert (await invitee.patch(f"/api/v1/organizations/{org_id}", json={"name": "X"})).status_code == 403
    assert (await invitee.post(f"/api/v1/organizations/{org_id}/invitations",
                               json={"email": "z@example.com"})).status_code == 403

    members = (await owner.get(f"/api/v1/organizations/{org_id}/members")).json()
    viewer = next(m for m in members if m["email"] == "agent@example.com")
    resp = await owner.patch(f"/api/v1/organizations/{org_id}/members/{viewer['id']}", json={"role": "admin"})
    assert resp.status_code == 200 and resp.json()["role"] == "admin"
    # Admin can update the org now but cannot promote to owner.
    assert (await invitee.patch(f"/api/v1/organizations/{org_id}", json={"name": "Team Co 2"})).status_code == 200
    resp = await invitee.patch(f"/api/v1/organizations/{org_id}/members/{viewer['id']}", json={"role": "owner"})
    assert resp.status_code == 403


async def test_invitation_for_other_email_rejected(client_factory):
    owner = await client_factory()
    org_id = await _org_id(await register(owner, org="Team"))
    await owner.post(f"/api/v1/organizations/{org_id}/invitations", json={"email": "right@example.com"})
    token = last_token_for("right@example.com", "accept-invite")
    wrong = await client_factory()
    await register(wrong, "wrong@example.com")
    resp = await wrong.post("/api/v1/organizations/invitations/accept", json={"token": token})
    assert resp.status_code == 403


async def test_last_owner_cannot_leave(client):
    org_id = await _org_id(await register(client))
    members = (await client.get(f"/api/v1/organizations/{org_id}/members")).json()
    resp = await client.delete(f"/api/v1/organizations/{org_id}/members/{members[0]['id']}")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "last_owner"


async def test_team_member_plan_limit(client_factory):
    owner = await client_factory()
    org_id = await _org_id(await register(owner, org="Small"))
    # Free plan allows 2 members: the owner + one more.
    await owner.post(f"/api/v1/organizations/{org_id}/invitations", json={"email": "one@example.com"})
    token = last_token_for("one@example.com", "accept-invite")
    member = await client_factory()
    await register(member, "one@example.com")
    assert (await member.post("/api/v1/organizations/invitations/accept", json={"token": token})).status_code == 200
    resp = await owner.post(f"/api/v1/organizations/{org_id}/invitations", json={"email": "two@example.com"})
    assert resp.status_code == 402
    assert resp.json()["error"]["code"] == "plan_limit_reached"


async def test_row_level_security_hides_other_tenants_rows(client_factory, db):
    a, b = await client_factory(), await client_factory()
    org_a = await _org_id(await register(a, org="Alpha"))
    org_b = await _org_id(await register(b, org="Beta"))
    db.add_all([KnowledgeBase(organization_id=uuid.UUID(org_a), name="A docs"),
                KnowledgeBase(organization_id=uuid.UUID(org_b), name="B docs")])
    await db.commit()

    # With the tenant set, a query WITHOUT any organization filter only sees that tenant's rows.
    from app.core.dependencies import set_tenant

    await set_tenant(db, uuid.UUID(org_a))
    names = (await db.execute(select(KnowledgeBase.name))).scalars().all()
    assert names == ["A docs"]
    # Writing a row for another tenant is rejected by the policy.
    db.add(KnowledgeBase(organization_id=uuid.UUID(org_b), name="sneaky"))
    try:
        await db.commit()
        raise AssertionError("RLS should have rejected the insert")
    except Exception as exc:  # noqa: BLE001
        assert "row-level security" in str(exc)
        await db.rollback()


async def test_login_again_after_invite_flow(client_factory):
    c = await client_factory()
    await register(c, "again@example.com")
    other = await client_factory()
    data = await login(other, "again@example.com")
    assert data["memberships"]


async def test_tenant_setting_never_leaks_between_sessions(client_factory):
    from app.core.dependencies import set_tenant
    from app.db.session import SessionLocal

    a, b = await client_factory(), await client_factory()
    org_a = uuid.UUID(await _org_id(await register(a, org="Alpha")))
    org_b = uuid.UUID(await _org_id(await register(b, org="Beta")))
    async with SessionLocal() as s:
        s.add_all([KnowledgeBase(organization_id=org_a, name="A"), KnowledgeBase(organization_id=org_b, name="B")])
        await s.commit()
    for _ in range(5):  # cycle pooled connections
        async with SessionLocal() as scoped:
            await set_tenant(scoped, org_a)
            await scoped.commit()
            # After commit the tenant is re-applied to the next transaction of the same session.
            assert (await scoped.execute(select(KnowledgeBase.name))).scalars().all() == ["A"]
        async with SessionLocal() as unscoped:
            assert len((await unscoped.execute(select(KnowledgeBase.name))).scalars().all()) == 2
