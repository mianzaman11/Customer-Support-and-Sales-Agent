from datetime import UTC, datetime, timedelta

from app.db.session import SessionLocal
from app.services.analytics_service import aggregate_day
from tests.helpers import register
from tests.test_chat import send, setup_agent


async def test_overview_reflects_database(client, queued, run_queued, fake_llm, run_leads):
    agent = await setup_agent(client, run_queued)
    fake_llm.replies = ["Standard shipping takes 3 to 5 business days [1]."]
    await send(client, agent["id"], "How many business days does standard shipping take?")
    await send(client, agent["id"], "I want to talk to a human")
    c3 = (await send(client, agent["id"], "I want to buy 5 Pro widgets, email me at b@c.com")).json()
    fake_llm.structured = [{}, {}, {"purchase_intent": "high", "quantity": "5 Pro widgets"}]
    await run_leads()
    await client.post(f"/api/v1/conversations/{c3['conversation_id']}/resolve")

    data = (await client.get("/api/v1/analytics/overview")).json()
    assert data["conversations"]["total"] == 3
    assert data["conversations"]["pending_handoff"] == 1
    assert data["conversations"]["resolved"] == 1
    assert data["conversations"]["active"] == 2
    assert data["leads"]["total"] == 1 and data["leads"]["qualified"] == 1
    assert data["ai"]["replies"] == 3  # two RAG answers + one handoff message
    assert data["usage"]["conversations_this_month"] == 3 and data["usage"]["plan"] == "free"
    assert len(data["recent_activity"]) == 3


async def test_series_uses_aggregated_metrics(client, queued, run_queued):
    agent = await setup_agent(client, run_queued)
    await send(client, agent["id"], "Hello")
    today = datetime.now(UTC).date()
    async with SessionLocal() as session:
        assert await aggregate_day(session, today) >= 1
        await aggregate_day(session, today)  # re-running updates, does not duplicate
    params = {"date_from": (today - timedelta(days=2)).isoformat(), "date_to": today.isoformat()}
    points = (await client.get("/api/v1/analytics/conversations", params=params)).json()["points"]
    assert [p["day"] for p in points][-1] == today.isoformat()
    assert points[-1]["conversations"] == 1 and points[0]["conversations"] == 0


async def test_lead_breakdown_and_isolation(client_factory, queued, run_queued, fake_llm, run_leads):
    a = await client_factory()
    agent = await setup_agent(a, run_queued)
    await send(a, agent["id"], "Buy today, email x@y.com")
    fake_llm.structured = [{"purchase_intent": "high", "urgency": "high"}]
    await run_leads()
    data = (await a.get("/api/v1/analytics/leads")).json()
    assert sum(data["by_temperature"].values()) == 1
    b = await client_factory()
    await register(b, org="Beta")
    other = (await b.get("/api/v1/analytics/overview")).json()
    assert other["conversations"]["total"] == 0 and other["leads"]["total"] == 0


async def test_invalid_range(client):
    await register(client)
    resp = await client.get("/api/v1/analytics/overview", params={"date_from": "2026-12-10", "date_to": "2026-12-01"})
    assert resp.status_code == 422
