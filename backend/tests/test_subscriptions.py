import asyncio
import json
import time

from app.core.config import settings
from app.services.payments import TestPaymentProvider, sign
from tests.helpers import last_token_for, register


def signed(payload: bytes, secret: str | None = None, ts: int | None = None) -> dict:
    return {"X-Webhook-Signature": sign(payload, secret or settings.test_webhook_secret, ts),
            "Content-Type": "application/json"}


def checkout_event(org_id: str, plan: str = "professional", event_id: str | None = None) -> bytes:
    body = json.loads(TestPaymentProvider.build_event("checkout.session.completed", {
        "id": "cs_test_1", "subscription": "sub_test_abc", "customer": "cus_1",
        "metadata": {"organization_id": org_id, "plan": plan}}))
    if event_id:
        body["id"] = event_id
    return json.dumps(body).encode()


async def test_plans_are_public(client_factory):
    anon = await client_factory()
    plans = (await anon.get("/api/v1/billing/plans")).json()
    assert [p["code"] for p in plans] == ["free", "starter", "professional", "business"]
    assert plans[0]["limits"]["agents"] == 1


async def test_new_org_is_on_free_plan_with_usage(client):
    await register(client)
    sub = (await client.get("/api/v1/billing/subscription")).json()
    assert sub["plan"]["code"] == "free" and sub["status"] == "active"
    assert sub["usage"]["team_members"] == 1


async def test_checkout_does_not_change_plan_until_webhook(client, client_factory):
    data = await register(client)
    org_id = data["memberships"][0]["organization_id"]
    resp = await client.post("/api/v1/billing/checkout", json={"plan": "starter"})
    assert resp.status_code == 200 and "test-checkout" in resp.json()["checkout_url"]
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "free"

    hook = await client_factory()
    payload = checkout_event(org_id, "starter")
    resp = await hook.post("/api/v1/billing/webhooks/test", content=payload, headers=signed(payload))
    assert resp.status_code == 200 and resp.json()["message"] == "processed"
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "starter"


async def test_webhook_signature_required(client, client_factory):
    data = await register(client)
    org_id = data["memberships"][0]["organization_id"]
    hook = await client_factory()
    payload = checkout_event(org_id)
    assert (await hook.post("/api/v1/billing/webhooks/test", content=payload)).status_code == 401
    bad = await hook.post("/api/v1/billing/webhooks/test", content=payload, headers=signed(payload, "wrong"))
    assert bad.status_code == 401
    old = await hook.post("/api/v1/billing/webhooks/test", content=payload,
                          headers=signed(payload, ts=int(time.time()) - 3600))
    assert old.status_code == 401
    tampered = payload.replace(b"professional", b"business")
    resp = await hook.post("/api/v1/billing/webhooks/test", content=tampered, headers=signed(payload))
    assert resp.status_code == 401
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "free"


async def test_webhook_replay_and_concurrency_are_idempotent(client, client_factory, db):
    from sqlalchemy import func, select

    from app.models import WebhookEvent

    data = await register(client)
    org_id = data["memberships"][0]["organization_id"]
    hook = await client_factory()
    payload = checkout_event(org_id, event_id="evt_same")
    results = await asyncio.gather(*[hook.post("/api/v1/billing/webhooks/test", content=payload,
                                               headers=signed(payload)) for _ in range(5)])
    messages = sorted(r.json()["message"] for r in results)
    assert messages == ["duplicate"] * 4 + ["processed"]
    assert (await db.execute(select(func.count()).select_from(WebhookEvent))).scalar_one() == 1


async def test_subscription_lifecycle_events(client, client_factory):
    data = await register(client)
    org_id = data["memberships"][0]["organization_id"]
    hook = await client_factory()

    async def deliver(event_type: str, obj: dict) -> None:
        payload = TestPaymentProvider.build_event(event_type, obj)
        assert (await hook.post("/api/v1/billing/webhooks/test", content=payload,
                                headers=signed(payload))).status_code == 200

    payload = checkout_event(org_id, "professional")
    await hook.post("/api/v1/billing/webhooks/test", content=payload, headers=signed(payload))
    await deliver("invoice.payment_failed", {"subscription": "sub_test_abc"})
    assert (await client.get("/api/v1/billing/subscription")).json()["status"] == "past_due"
    await deliver("customer.subscription.updated", {"id": "sub_test_abc", "status": "active",
                                                    "current_period_end": int(time.time()) + 86400})
    sub = (await client.get("/api/v1/billing/subscription")).json()
    assert sub["status"] == "active" and sub["current_period_end"]
    await deliver("customer.subscription.deleted", {"id": "sub_test_abc"})
    assert (await client.get("/api/v1/billing/subscription")).json()["plan"]["code"] == "free"


async def test_upgrade_raises_limits(client):
    await register(client)
    assert (await client.post("/api/v1/agents", json={"name": "A", "business_name": "B"})).status_code == 201
    assert (await client.post("/api/v1/agents", json={"name": "C", "business_name": "B"})).status_code == 402
    session = (await client.post("/api/v1/billing/checkout", json={"plan": "starter"})).json()["session_id"]
    resp = await client.post("/api/v1/billing/test/complete-checkout", json={"session_id": session, "plan": "starter"})
    assert resp.status_code == 200
    assert (await client.post("/api/v1/agents", json={"name": "C", "business_name": "B"})).status_code == 201


async def test_only_owner_manages_billing(client_factory):
    owner = await client_factory()
    data = await register(owner, org="Team")
    org_id = data["memberships"][0]["organization_id"]
    await owner.post(f"/api/v1/organizations/{org_id}/invitations", json={"email": "adm@example.com", "role": "admin"})
    admin = await client_factory()
    await register(admin, "adm@example.com")
    await admin.post("/api/v1/organizations/invitations/accept",
                     json={"token": last_token_for("adm@example.com", "accept-invite")})
    admin.headers["X-Organization-ID"] = org_id
    assert (await admin.get("/api/v1/billing/subscription")).status_code == 200
    assert (await admin.post("/api/v1/billing/checkout", json={"plan": "starter"})).status_code == 403


async def test_checkout_idempotency(client):
    await register(client)
    headers = {"Idempotency-Key": "checkout-1"}
    a = await client.post("/api/v1/billing/checkout", json={"plan": "starter"}, headers=headers)
    b = await client.post("/api/v1/billing/checkout", json={"plan": "starter"}, headers=headers)
    assert a.json() == b.json()
