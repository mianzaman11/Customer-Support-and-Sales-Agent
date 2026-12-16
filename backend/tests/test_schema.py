import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.models import Membership, Organization, User
from app.models.enums import Role


async def test_all_tables_exist(db):
    rows = await db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
    tables = {r[0] for r in rows}
    for expected in ("users", "organizations", "memberships", "agents", "documents", "document_chunks",
                     "conversations", "messages", "leads", "subscriptions", "idempotency_records"):
        assert expected in tables


async def test_vector_extension_enabled(db):
    result = await db.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))
    assert result.scalar() == "vector"


async def test_membership_is_unique_per_user_and_org(db):
    user = User(email="a@example.com", full_name="A", password_hash="x")
    org = Organization(name="Acme", slug="acme")
    db.add_all([user, org])
    await db.flush()
    db.add(Membership(user_id=user.id, organization_id=org.id, role=Role.OWNER))
    await db.flush()
    db.add(Membership(user_id=user.id, organization_id=org.id, role=Role.ADMIN))
    with pytest.raises(IntegrityError):
        await db.flush()
    await db.rollback()


async def test_transaction_rollback_leaves_no_partial_rows(db):
    org_id = uuid.uuid4()
    try:
        async with db.begin():
            db.add(Organization(id=org_id, name="Half", slug="half"))
            await db.flush()
            db.add(Membership(user_id=uuid.uuid4(), organization_id=org_id, role=Role.OWNER))  # bad FK
            await db.flush()
    except IntegrityError:
        pass
    result = await db.execute(select(Organization).where(Organization.id == org_id))
    assert result.scalar_one_or_none() is None


async def test_role_check_constraint_rejects_unknown_role(db):
    org = Organization(name="B", slug="b")
    user = User(email="b@example.com", full_name="B", password_hash="x")
    db.add_all([org, user])
    await db.flush()
    with pytest.raises(IntegrityError):
        await db.execute(
            text("INSERT INTO memberships (id, user_id, organization_id, role, created_at, updated_at) "
                 "VALUES (gen_random_uuid(), :u, :o, 'superuser', now(), now())"),
            {"u": user.id, "o": org.id})
    await db.rollback()
