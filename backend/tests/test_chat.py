import asyncio
import uuid

from sqlalchemy import func, select

from app.llm.base import LLMUnavailableError
from app.models import LLMUsage, Message
from tests.helpers import register
from tests.test_knowledge_base import make_kb, upload


async def setup_agent(client, run_queued, **agent_overrides) -> dict:
    await register(client)
    kb = await make_kb(client)
    await upload(client, kb, "shipping.txt", b"Standard shipping takes 3 to 5 business days within Pakistan.")
    await upload(client, kb, "pricing.txt", b"The Pro widget costs 49 USD per month.")
    await run_queued()
    body = {"name": "Ava", "business_name": "Acme", "knowledge_base_ids": [kb], **agent_overrides}
    resp = await client.post("/api/v1/agents", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def send(client, agent_id, content, conversation_id=None, key=None):
    headers = {"Idempotency-Key": key} if key else {}
    return await client.post("/api/v1/chat/messages", headers=headers,
                             json={"agent_id": agent_id, "content": content, "conversation_id": conversation_id})


async def test_dashboard_chat_reply_with_sources_and_history(client, queued, run_queued, fake_llm, db):
    agent = await setup_agent(client, run_queued)
    fake_llm.replies = ["Standard shipping takes 3 to 5 business days [1].", "You're welcome!"]
    resp = await send(client, agent["id"], "How many business days does standard shipping take?")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "open" and data["reply"]["role"] == "ai"
    assert data["reply"]["sources"][0]["filename"] == "shipping.txt"

    resp = await send(client, agent["id"], "Thanks", data["conversation_id"])
    assert resp.json()["conversation_id"] == data["conversation_id"]
    second_prompt = fake_llm.calls[1]
    assert any(m.role == "assistant" and "3 to 5" in m.content for m in second_prompt)
    assert (await db.execute(select(func.count()).select_from(LLMUsage))).scalar_one() == 2

    detail = (await client.get(f"/api/v1/conversations/{data['conversation_id']}")).json()
    assert [m["role"] for m in detail["messages"]] == ["customer", "ai", "customer", "ai"]


async def test_idempotent_send_does_not_duplicate(client, queued, run_queued, fake_llm, db):
    agent = await setup_agent(client, run_queued)
    key = str(uuid.uuid4())
    first = await send(client, agent["id"], "Hello", key=key)
    second = await send(client, agent["id"], "Hello", key=key)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert len(fake_llm.calls) == 1
    assert (await db.execute(select(func.count()).select_from(Message))).scalar_one() == 2
    reused = await send(client, agent["id"], "Different text", key=key)
    assert reused.status_code == 422 and reused.json()["error"]["code"] == "idempotency_key_reused"


async def test_concurrent_duplicates_process_once(client, queued, run_queued, fake_llm, db):
    agent = await setup_agent(client, run_queued)
    key = str(uuid.uuid4())
    results = await asyncio.gather(*[send(client, agent["id"], "Hi there", key=key) for _ in range(5)])
    codes = sorted(r.status_code for r in results)
    assert codes.count(200) >= 1 and set(codes) <= {200, 409}
    assert len(fake_llm.calls) == 1
    assert (await db.execute(select(func.count()).select_from(Message))).scalar_one() == 2


async def test_failed_request_releases_idempotency_key(client, queued, run_queued, fake_llm):
    agent = await setup_agent(client, run_queued)
    key = str(uuid.uuid4())
    bad = await send(client, agent["id"], "Hello", conversation_id=str(uuid.uuid4()), key=key)
    assert bad.status_code == 404
    # The same key can be used again after a failure (no stale "processing" record).
    retry = await send(client, agent["id"], "Hello", conversation_id=str(uuid.uuid4()), key=key)
    assert retry.status_code == 404


async def test_customer_asks_for_human(client, queued, run_queued, fake_llm):
    agent = await setup_agent(client, run_queued)
    resp = (await send(client, agent["id"], "Can I talk to a real person please?")).json()
    assert resp["handoff"] is True and resp["status"] == "pending_handoff" and resp["ai_enabled"] is False
    assert not fake_llm.calls
    follow = (await send(client, agent["id"], "Hello?", resp["conversation_id"])).json()
    assert follow["reply"] is None and not fake_llm.calls


async def test_low_confidence_escalates_after_two_turns(client, queued, run_queued, fake_llm):
    agent = await setup_agent(client, run_queued)
    first = (await send(client, agent["id"], "Do you sell telescopes for astronomy?")).json()
    assert first["handoff"] is False and first["reply"]["confidence"] == 0.0
    second = (await send(client, agent["id"], "What about microscopes for biology?", first["conversation_id"])).json()
    assert second["handoff"] is True and second["status"] == "pending_handoff"


async def test_ai_error_is_handled_gracefully(client, queued, run_queued, fake_llm, db):
    agent = await setup_agent(client, run_queued)
    fake_llm.replies = [LLMUnavailableError()]
    resp = await send(client, agent["id"], "Hello")
    assert resp.status_code == 200
    assert "trouble answering" in resp.json()["reply"]["content"]
    usage = (await db.execute(select(LLMUsage))).scalar_one()
    assert usage.success is False and usage.error_code == "llm_unavailable"


async def test_closed_conversation_rejects_messages(client, queued, run_queued):
    agent = await setup_agent(client, run_queued)
    conv = (await send(client, agent["id"], "Hello")).json()["conversation_id"]
    assert (await client.post(f"/api/v1/conversations/{conv}/close")).json()["status"] == "closed"
    resp = await send(client, agent["id"], "Still there?", conv)
    assert resp.status_code == 400 and resp.json()["error"]["code"] == "conversation_closed"


async def test_monthly_conversation_limit(client, queued, run_queued, monkeypatch):
    from app.core import plans

    agent = await setup_agent(client, run_queued)
    free = plans.PLANS[plans.PlanCode.FREE]
    monkeypatch.setitem(plans.PLANS, plans.PlanCode.FREE,
                        plans.Plan(free.code, free.name, 0, "", plans.PlanLimits(1, 1, 10, 25, 2, 300)))
    assert (await send(client, agent["id"], "One")).status_code == 200
    resp = await send(client, agent["id"], "Two")
    assert resp.status_code == 402


async def test_conversation_list_filters(client, queued, run_queued):
    agent = await setup_agent(client, run_queued)
    await send(client, agent["id"], "Hello about shipping")
    await send(client, agent["id"], "Can I speak to a human")
    page = (await client.get("/api/v1/conversations", params={"status": "pending_handoff"})).json()
    assert page["total"] == 1
    page = (await client.get("/api/v1/conversations", params={"search": "shipping"})).json()
    assert page["total"] == 1 and page["items"][0]["last_message_preview"]


async def test_other_org_cannot_chat_with_agent(client_factory, queued, run_queued):
    a = await client_factory()
    agent = await setup_agent(a, run_queued)
    b = await client_factory()
    await register(b, org="Beta")
    assert (await send(b, agent["id"], "Hi")).status_code == 404
