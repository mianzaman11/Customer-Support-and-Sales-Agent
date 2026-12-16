import uuid

from tests.test_chat import setup_agent

ORIGIN = "https://shop.example.com"


async def session_for(client, public_key, origin=ORIGIN):
    resp = await client.post(f"/api/v1/public/agents/{public_key}/sessions", json={}, headers={"Origin": origin})
    assert resp.status_code == 200, resp.text
    return resp.json()["visitor_token"]


async def test_widget_flow(client, client_factory, queued, run_queued, fake_llm):
    agent = await setup_agent(client, run_queued, allowed_origins=[ORIGIN])
    widget = await client_factory()  # no cookies, like a browser on another site
    cfg = await widget.get(f"/api/v1/public/agents/{agent['public_key']}", headers={"Origin": ORIGIN})
    assert cfg.status_code == 200
    assert set(cfg.json()) == {"public_key", "name", "business_name", "welcome_message"}
    assert cfg.headers["access-control-allow-origin"] == ORIGIN

    token = await session_for(widget, agent["public_key"])
    headers = {"Origin": ORIGIN, "X-Visitor-Token": token}
    fake_llm.replies = ["Shipping takes 3 to 5 business days [1]."]
    resp = await widget.post("/api/v1/public/chat/messages", headers=headers,
                             json={"content": "How long does standard shipping take?"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "sources" not in data["reply"] and "confidence" not in data["reply"]
    history = await widget.get(f"/api/v1/public/chat/conversations/{data['conversation_id']}/messages",
                               headers=headers)
    assert [m["role"] for m in history.json()] == ["customer", "ai"]

    # The owner sees the widget conversation in the dashboard.
    listing = (await client.get("/api/v1/conversations", params={"channel": "widget"})).json()
    assert listing["total"] == 1


async def test_origin_not_allowed(client, client_factory, queued, run_queued):
    agent = await setup_agent(client, run_queued, allowed_origins=[ORIGIN])
    widget = await client_factory()
    resp = await widget.get(f"/api/v1/public/agents/{agent['public_key']}", headers={"Origin": "https://evil.test"})
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "origin_not_allowed"


async def test_preflight(client_factory):
    widget = await client_factory()
    resp = await widget.options("/api/v1/public/chat/messages", headers={
        "Origin": "https://any.site", "Access-Control-Request-Method": "POST"})
    assert resp.status_code == 204
    assert resp.headers["access-control-allow-origin"] == "https://any.site"
    assert "access-control-allow-credentials" not in resp.headers


async def test_visitor_cannot_read_other_visitors_conversation(client, client_factory, queued, run_queued):
    agent = await setup_agent(client, run_queued)
    v1, v2 = await client_factory(), await client_factory()
    t1 = await session_for(v1, agent["public_key"])
    t2 = await session_for(v2, agent["public_key"])
    conv = (await v1.post("/api/v1/public/chat/messages", headers={"X-Visitor-Token": t1},
                          json={"content": "Hello"})).json()["conversation_id"]
    resp = await v2.get(f"/api/v1/public/chat/conversations/{conv}/messages", headers={"X-Visitor-Token": t2})
    assert resp.status_code == 404
    resp = await v2.post("/api/v1/public/chat/messages", headers={"X-Visitor-Token": t2},
                         json={"content": "hijack", "conversation_id": conv})
    assert resp.status_code == 404


async def test_invalid_token_and_inactive_agent(client, client_factory, queued, run_queued):
    agent = await setup_agent(client, run_queued)
    widget = await client_factory()
    resp = await widget.post("/api/v1/public/chat/messages", headers={"X-Visitor-Token": "garbage"},
                             json={"content": "hi"})
    assert resp.status_code == 401
    token = await session_for(widget, agent["public_key"])
    await client.patch(f"/api/v1/agents/{agent['id']}", json={"is_active": False})
    resp = await widget.post("/api/v1/public/chat/messages", headers={"X-Visitor-Token": token},
                             json={"content": "hi"})
    assert resp.status_code == 404
    assert (await widget.get(f"/api/v1/public/agents/{uuid.uuid4()}")).status_code == 404


async def test_public_handoff_and_close(client, client_factory, queued, run_queued, fake_llm):
    agent = await setup_agent(client, run_queued)
    widget = await client_factory()
    token = await session_for(widget, agent["public_key"])
    h = {"X-Visitor-Token": token}
    conv = (await widget.post("/api/v1/public/chat/messages", headers=h, json={"content": "Hi"})).json()
    cid = conv["conversation_id"]
    assert (await widget.post(f"/api/v1/public/chat/conversations/{cid}/handoff", headers=h)).status_code == 200
    detail = (await client.get(f"/api/v1/conversations/{cid}")).json()
    assert detail["status"] == "pending_handoff"
    assert (await widget.post(f"/api/v1/public/chat/conversations/{cid}/close", headers=h)).status_code == 200
    assert (await client.get(f"/api/v1/conversations/{cid}")).json()["status"] == "closed"


async def test_public_chat_rate_limit(client, client_factory, queued, run_queued, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "public_chat_rate_limit_per_minute", 2)
    agent = await setup_agent(client, run_queued)
    widget = await client_factory()
    token = await session_for(widget, agent["public_key"])
    codes = [(await widget.post("/api/v1/public/chat/messages", headers={"X-Visitor-Token": token},
                                json={"content": f"msg {i}"})).status_code for i in range(3)]
    assert codes == [200, 200, 429]


async def test_dashboard_cookie_is_not_needed_and_not_accepted_for_widget(client, queued, run_queued):
    agent = await setup_agent(client, run_queued)
    # A logged-in dashboard user still needs a visitor token for public chat.
    resp = await client.post("/api/v1/public/chat/messages", json={"content": "hi"})
    assert resp.status_code == 401
    assert agent["public_key"]
