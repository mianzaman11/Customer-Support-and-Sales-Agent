"""Cross-cutting security checks that don't belong to one feature."""

from httpx import ASGITransport, AsyncClient

from tests.helpers import register
from tests.test_leads import send, setup_agent


async def test_api_responses_carry_security_headers(client):
    resp = await client.get("/api/v1/health/live")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in resp.headers["Content-Security-Policy"]
    assert "camera=()" in resp.headers["Permissions-Policy"]
    docs = await client.get("/api/v1/docs")
    assert "Content-Security-Policy" not in docs.headers  # Swagger UI loads its own scripts


async def test_unexpected_errors_do_not_leak_internals():
    from fastapi import FastAPI

    from app.core.exceptions import register_exception_handlers

    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    async def boom():
        raise RuntimeError("password=hunter2 at /srv/secret/path.py")

    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        resp = await c.get("/boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "internal_error"
    assert "hunter2" not in resp.text and "/srv" not in resp.text


async def test_other_org_cannot_read_or_download_an_export(client_factory, queued, run_queued, fake_llm, run_leads,
                                                           export_queue):
    from app.db.session import SessionLocal
    from app.services.job_service import run_lead_export

    a = await client_factory()
    agent = await setup_agent(a, run_queued)
    await send(a, agent["id"], "I want to buy, email me at secret@corp.com")
    fake_llm.structured = [{"purchase_intent": "high"}]
    await run_leads()
    job = (await a.post("/api/v1/leads/exports", json={})).json()
    async with SessionLocal() as session:
        await run_lead_export(session, export_queue.pop())

    b = await client_factory()
    await register(b, org="Rival")
    assert (await b.get(f"/api/v1/jobs/{job['id']}")).status_code == 404
    download = await b.get(f"/api/v1/jobs/{job['id']}/download")
    assert download.status_code == 404
    assert "secret@corp.com" not in download.text


async def test_requests_without_org_membership_are_refused(client_factory):
    a = await client_factory()
    await register(a, org="Alpha")
    b = await client_factory()
    await register(b, org="Beta")
    # B points its organization header at A's org: membership is checked, not trusted.
    b.headers["X-Organization-ID"] = a.headers["X-Organization-ID"]
    resp = await b.get("/api/v1/agents")
    assert resp.status_code in (403, 404)
    assert resp.json()["error"]["code"] in ("forbidden", "not_found", "not_a_member")
