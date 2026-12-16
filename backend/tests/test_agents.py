from app.core.redis import get_redis
from tests.helpers import register

AGENT = {"name": "Ava", "business_name": "Acme", "welcome_message": "Hi there!", "languages": ["en", "ur"],
         "allowed_origins": ["https://shop.example.com/"]}


async def test_create_list_update_delete_agent(client):
    await register(client)
    kb = (await client.post("/api/v1/knowledge/bases", json={"name": "Docs"})).json()["id"]
    resp = await client.post("/api/v1/agents", json={**AGENT, "knowledge_base_ids": [kb]})
    assert resp.status_code == 201, resp.text
    agent = resp.json()
    assert agent["public_key"].startswith("pk_")
    assert agent["knowledge_base_ids"] == [kb]
    assert agent["allowed_origins"] == ["https://shop.example.com"]
    assert agent["public_key"] in agent["embed_snippet"]
    assert agent["lead_settings"]["hot_threshold"] == 65

    resp = await client.patch(f"/api/v1/agents/{agent['id']}", json={"tone": "formal", "is_active": False})
    assert resp.json()["tone"] == "formal" and resp.json()["is_active"] is False
    assert len((await client.get("/api/v1/agents")).json()) == 1
    assert (await client.delete(f"/api/v1/agents/{agent['id']}")).status_code == 204
    assert (await client.get(f"/api/v1/agents/{agent['id']}")).status_code == 404


async def test_validation(client):
    await register(client)
    bad = await client.post("/api/v1/agents", json={**AGENT, "languages": ["english"]})
    assert bad.status_code == 422
    bad = await client.post("/api/v1/agents", json={**AGENT, "allowed_origins": ["javascript:alert(1)"]})
    assert bad.status_code == 422
    bad = await client.post("/api/v1/agents", json={**AGENT, "lead_settings": {"warm_threshold": 80,
                                                                               "hot_threshold": 50}})
    assert bad.status_code == 422


async def test_cannot_attach_other_orgs_knowledge_base(client_factory):
    a, b = await client_factory(), await client_factory()
    await register(a, org="Alpha")
    await register(b, org="Beta")
    kb_a = (await a.post("/api/v1/knowledge/bases", json={"name": "A"})).json()["id"]
    resp = await b.post("/api/v1/agents", json={**AGENT, "knowledge_base_ids": [kb_a]})
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "invalid_knowledge_base"


async def test_agents_isolated_between_orgs(client_factory):
    a, b = await client_factory(), await client_factory()
    await register(a, org="Alpha")
    await register(b, org="Beta")
    agent = (await a.post("/api/v1/agents", json=AGENT)).json()
    assert (await b.get(f"/api/v1/agents/{agent['id']}")).status_code == 404
    assert (await b.patch(f"/api/v1/agents/{agent['id']}", json={"name": "x"})).status_code == 404
    assert (await b.get("/api/v1/agents")).json() == []


async def test_free_plan_allows_one_agent(client):
    await register(client)
    assert (await client.post("/api/v1/agents", json=AGENT)).status_code == 201
    resp = await client.post("/api/v1/agents", json={**AGENT, "name": "Second"})
    assert resp.status_code == 402


async def test_cache_invalidated_on_update_and_rotation(client, db):
    from app.services.agent_service import get_agent_by_public_key

    await register(client)
    agent = (await client.post("/api/v1/agents", json=AGENT)).json()
    cached = await get_agent_by_public_key(db, agent["public_key"])
    assert cached.name == "Ava"
    assert await get_redis().exists(f"agent:pk:{agent['public_key']}")
    await client.patch(f"/api/v1/agents/{agent['id']}", json={"name": "Bella"})
    assert not await get_redis().exists(f"agent:pk:{agent['public_key']}")
    assert (await get_agent_by_public_key(db, agent["public_key"])).name == "Bella"
    rotated = (await client.post(f"/api/v1/agents/{agent['id']}/rotate-key")).json()
    assert rotated["public_key"] != agent["public_key"]
    assert await get_agent_by_public_key(db, agent["public_key"]) is None
