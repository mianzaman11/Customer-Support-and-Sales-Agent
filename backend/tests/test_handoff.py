from app.schemas.agent import HandoffSettings
from app.services.handoff_rules import check_ai_answer, check_customer_message
from tests.helpers import last_token_for, register
from tests.test_chat import send, setup_agent
from tests.test_public_widget import session_for


def test_rules():
    s = HandoffSettings()
    assert check_customer_message("can I speak to a human?", s).handoff
    assert check_customer_message("I want a refund", s).handoff
    assert not check_customer_message("what are your hours?", s).handoff
    assert not check_customer_message("talk to a human", HandoffSettings(enabled=False)).handoff
    assert not check_ai_answer(0.1, [], s).handoff
    assert check_ai_answer(0.1, [0.2], s).handoff
    assert not check_ai_answer(0.1, [0.2, 0.9], s).handoff


async def test_full_handoff_lifecycle(client, client_factory, queued, run_queued, fake_llm):
    agent = await setup_agent(client, run_queued)
    widget = await client_factory()
    token = await session_for(widget, agent["public_key"])
    h = {"X-Visitor-Token": token}
    cid = (await widget.post("/api/v1/public/chat/messages", headers=h, json={"content": "Hi"})).json()[
        "conversation_id"]
    calls_before = len(fake_llm.calls)

    conv = (await client.post(f"/api/v1/conversations/{cid}/take-over")).json()
    assert conv["status"] == "human_active" and conv["ai_enabled"] is False and conv["assigned_user_id"]

    # Customer writes; the AI must stay silent.
    resp = (await widget.post("/api/v1/public/chat/messages", headers=h,
                              json={"content": "Are you a real person?", "conversation_id": cid})).json()
    assert resp["reply"] is None and len(fake_llm.calls) == calls_before

    reply = await client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Yes, I'm Omar. How can I help?"})
    assert reply.status_code == 201 and reply.json()["role"] == "human"
    history = (await widget.get(f"/api/v1/public/chat/conversations/{cid}/messages", headers=h)).json()
    assert history[-1]["role"] == "human" and "Omar" in history[-1]["content"]

    note = await client.post(f"/api/v1/conversations/{cid}/notes", json={"body": "VIP customer"})
    assert note.status_code == 201
    assert all("VIP" not in m["content"] for m in history)  # internal notes never reach the customer

    resolved = (await client.post(f"/api/v1/conversations/{cid}/resolve")).json()
    assert resolved["status"] == "resolved" and resolved["resolved_at"]

    back = (await client.post(f"/api/v1/conversations/{cid}/reactivate-ai")).json()
    assert back["status"] == "open" and back["ai_enabled"] is True
    resp = (await widget.post("/api/v1/public/chat/messages", headers=h,
                              json={"content": "One more question", "conversation_id": cid})).json()
    assert resp["reply"] is not None and len(fake_llm.calls) == calls_before + 1


async def test_human_reply_takes_over_pending_conversation(client, queued, run_queued, fake_llm):
    agent = await setup_agent(client, run_queued)
    cid = (await send(client, agent["id"], "I need a human")).json()["conversation_id"]
    await client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Hello, I'm here"})
    detail = (await client.get(f"/api/v1/conversations/{cid}")).json()
    assert detail["status"] == "human_active"


async def test_assign_only_to_members_who_can_handle(client_factory, queued, run_queued):
    owner = await client_factory()
    data = await register(owner, org="Team")
    org_id = data["memberships"][0]["organization_id"]
    # free plan allows 2 members; owner + viewer
    await owner.post(f"/api/v1/organizations/{org_id}/invitations", json={"email": "view@example.com", "role": "viewer"})
    viewer = await client_factory()
    vdata = await register(viewer, "view@example.com")
    await viewer.post("/api/v1/organizations/invitations/accept",
                      json={"token": last_token_for("view@example.com", "accept-invite")})
    viewer.headers["X-Organization-ID"] = org_id

    kb = (await owner.post("/api/v1/knowledge/bases", json={"name": "Docs"})).json()["id"]
    agent = (await owner.post("/api/v1/agents", json={"name": "A", "business_name": "B",
                                                       "knowledge_base_ids": [kb]})).json()
    cid = (await send(owner, agent["id"], "Hello")).json()["conversation_id"]

    resp = await owner.post(f"/api/v1/conversations/{cid}/assign", json={"user_id": vdata["user"]["id"]})
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "invalid_assignee"
    resp = await owner.post(f"/api/v1/conversations/{cid}/assign", json={"user_id": data["user"]["id"]})
    assert resp.json()["assigned_user_id"] == data["user"]["id"]
    # Viewers can read but not take over.
    assert (await viewer.get(f"/api/v1/conversations/{cid}")).status_code == 200
    assert (await viewer.post(f"/api/v1/conversations/{cid}/take-over")).status_code == 403
    mine = (await owner.get("/api/v1/conversations", params={"assigned_to_me": True})).json()
    assert mine["total"] == 1


async def test_other_org_cannot_take_over(client_factory, queued, run_queued):
    a = await client_factory()
    agent = await setup_agent(a, run_queued)
    cid = (await send(a, agent["id"], "Hello")).json()["conversation_id"]
    b = await client_factory()
    await register(b, org="Beta")
    for path in ("take-over", "resolve", "reactivate-ai"):
        assert (await b.post(f"/api/v1/conversations/{cid}/{path}")).status_code == 404
    assert (await b.post(f"/api/v1/conversations/{cid}/messages", json={"content": "x"})).status_code == 404
