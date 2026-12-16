import csv
import io

from app.schemas.agent import LeadSettings
from app.services.lead_scoring import LeadSignals, score_signals, verify_signals
from tests.test_chat import send, setup_agent


def test_scoring_is_explainable_and_configurable():
    signals = LeadSignals(purchase_intent="high", budget="5000 USD", quantity="20 units", email="a@b.com",
                          urgency="medium")
    result = score_signals(signals, LeadSettings())
    assert result.score == 30 + 15 + 10 + 15 + 9  # intent + budget + quantity + email + 60% urgency
    assert result.temperature.value == "hot"
    assert {item["signal"] for item in result.breakdown} == {"purchase_intent", "budget", "quantity", "email",
                                                            "urgency"}
    custom = LeadSettings(warm_threshold=10, hot_threshold=90)
    assert score_signals(signals, custom).temperature.value == "warm"
    assert score_signals(LeadSignals(), LeadSettings()).score == 0


def test_invented_contact_details_are_dropped():
    text = "Hi, I'm Sara from Nova Ltd. I need 20 chairs, budget around 3000. Email sara@nova.io"
    invented = LeadSignals(name="Sara", company="Nova Ltd", email="ceo@nova.io", phone="+1 555 0100 222",
                           budget="5000", quantity="20 chairs")
    verified = verify_signals(invented, text)
    assert verified.name == "Sara" and verified.company == "Nova Ltd"
    assert verified.email == "sara@nova.io"  # invented one dropped, real one found by regex
    assert verified.phone is None
    assert verified.budget is None  # 5000 was never said
    assert verified.quantity == "20 chairs"


async def test_lead_created_from_conversation_and_updated_not_duplicated(client, queued, run_queued, fake_llm,
                                                                         run_leads):
    agent = await setup_agent(client, run_queued)
    conv = (await send(client, agent["id"], "I want to buy 10 Pro widgets this week")).json()["conversation_id"]
    fake_llm.structured = [{"purchase_intent": "high", "quantity": "10 Pro widgets", "urgency": "high",
                            "product_interest": "Pro widget"}]
    await run_leads()
    leads = (await client.get("/api/v1/leads")).json()
    assert leads["total"] == 1
    lead = leads["items"][0]
    assert lead["temperature"] == "hot" and lead["score"] == 30 + 10 + 15 + 10
    assert lead["email"] is None

    await send(client, agent["id"], "My email is buyer@shop.pk", conv)
    fake_llm.structured = [{"purchase_intent": "high", "quantity": "10 Pro widgets", "urgency": "high",
                            "product_interest": "Pro widget", "email": "buyer@shop.pk"}]
    await run_leads()
    leads = (await client.get("/api/v1/leads")).json()
    assert leads["total"] == 1
    assert leads["items"][0]["email"] == "buyer@shop.pk" and leads["items"][0]["score"] == 80


async def test_small_talk_creates_no_lead(client, queued, run_queued, fake_llm, run_leads):
    agent = await setup_agent(client, run_queued)
    await send(client, agent["id"], "hello")
    fake_llm.structured = [{}]
    assert await run_leads() == [None]
    assert (await client.get("/api/v1/leads")).json()["total"] == 0


async def test_extraction_failure_falls_back_to_regex(client, queued, run_queued, fake_llm, run_leads):
    from app.llm.base import LLMTimeoutError

    agent = await setup_agent(client, run_queued)
    await send(client, agent["id"], "Please call me on +92 300 1234567")
    fake_llm.structured = [LLMTimeoutError()]
    await run_leads()
    lead = (await client.get("/api/v1/leads")).json()["items"][0]
    assert lead["phone"] == "+92 300 1234567"


async def test_sales_team_updates_notes_filters_and_export(client, queued, run_queued, fake_llm, run_leads):
    agent = await setup_agent(client, run_queued)
    await send(client, agent["id"], "=HYPERLINK(evil) I want to order, email x@y.com")
    fake_llm.structured = [{"purchase_intent": "high", "name": "=HYPERLINK(evil)"}]
    await run_leads()
    lead = (await client.get("/api/v1/leads")).json()["items"][0]

    resp = await client.patch(f"/api/v1/leads/{lead['id']}", json={"status": "contacted"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "contacted"
    assert (await client.post(f"/api/v1/leads/{lead['id']}/notes", json={"body": "Called, follow up Monday"})
            ).status_code == 201
    detail = (await client.get(f"/api/v1/leads/{lead['id']}")).json()
    assert detail["notes"][0]["body"] == "Called, follow up Monday"

    assert (await client.get("/api/v1/leads", params={"status": "new"})).json()["total"] == 0
    assert (await client.get("/api/v1/leads", params={"search": "x@y"})).json()["total"] == 1
    assert (await client.get("/api/v1/leads", params={"min_score": 99})).json()["total"] == 0

    export = await client.get("/api/v1/leads/export")
    assert export.status_code == 200 and export.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(export.text)))
    assert rows[0][:3] == ["created_at", "name", "email"]
    assert rows[1][1] == "'=HYPERLINK(evil)"  # formula neutralised


async def test_background_export_job(client, queued, run_queued, fake_llm, run_leads, export_queue):
    from app.db.session import SessionLocal
    from app.services.job_service import run_lead_export

    agent = await setup_agent(client, run_queued)
    await send(client, agent["id"], "I'd like to buy, contact me at lead@corp.com")
    fake_llm.structured = [{"purchase_intent": "medium"}]
    await run_leads()
    job = (await client.post("/api/v1/leads/exports", json={"temperature": None})).json()
    assert job["status"] == "pending" and export_queue
    async with SessionLocal() as session:
        await run_lead_export(session, export_queue.pop())
    job = (await client.get(f"/api/v1/jobs/{job['id']}")).json()
    assert job["status"] == "completed" and job["download_url"]
    download = await client.get(job["download_url"])
    assert "lead@corp.com" in download.text


async def test_leads_isolated_between_orgs(client_factory, queued, run_queued, fake_llm, run_leads):
    from tests.helpers import register

    a = await client_factory()
    agent = await setup_agent(a, run_queued)
    await send(a, agent["id"], "Buy now, email me at a@a.com")
    fake_llm.structured = [{"purchase_intent": "high"}]
    await run_leads()
    lead = (await a.get("/api/v1/leads")).json()["items"][0]
    b = await client_factory()
    await register(b, org="Beta")
    assert (await b.get(f"/api/v1/leads/{lead['id']}")).status_code == 404
    assert (await b.patch(f"/api/v1/leads/{lead['id']}", json={"status": "won"})).status_code == 404
    assert (await b.get("/api/v1/leads")).json()["total"] == 0
    assert "a@a.com" not in (await b.get("/api/v1/leads/export")).text
