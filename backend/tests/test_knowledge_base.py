import asyncio

from sqlalchemy import func, select

from app.models import DocumentChunk
from tests.files import make_pdf
from tests.helpers import register


async def make_kb(client, name="Docs") -> str:
    resp = await client.post("/api/v1/knowledge/bases", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def upload(client, kb_id, filename, content, ctype="text/plain"):
    return await client.post("/api/v1/knowledge/documents", data={"knowledge_base_id": kb_id},
                             files={"file": (filename, content, ctype)})


async def test_upload_process_and_list(client, queued, run_queued, db):
    await register(client)
    kb = await make_kb(client)
    resp = await upload(client, kb, "faq.txt", b"Shipping takes 3 days.\n\nReturns are free within 30 days.")
    assert resp.status_code == 202, resp.text
    doc = resp.json()
    assert doc["status"] == "pending" and len(queued) == 1

    await run_queued()
    resp = await client.get(f"/api/v1/knowledge/documents/{doc['id']}")
    assert resp.json()["status"] == "completed"
    assert resp.json()["chunk_count"] >= 1
    count = (await db.execute(select(func.count()).select_from(DocumentChunk))).scalar_one()
    assert count == resp.json()["chunk_count"]

    listing = await client.get("/api/v1/knowledge/documents", params={"status": "completed", "search": "faq"})
    assert listing.json()["total"] == 1


async def test_pdf_upload(client, queued, run_queued):
    await register(client)
    kb = await make_kb(client)
    resp = await upload(client, kb, "policy.pdf", make_pdf("Warranty lasts two years"), "application/pdf")
    assert resp.status_code == 202
    await run_queued()
    assert (await client.get(f"/api/v1/knowledge/documents/{resp.json()['id']}")).json()["status"] == "completed"


async def test_rejects_bad_files(client, queued, monkeypatch):
    from app.core.config import settings

    await register(client)
    kb = await make_kb(client)
    assert (await upload(client, kb, "virus.exe", b"MZ...")).status_code == 422
    assert (await upload(client, kb, "fake.pdf", b"hello")).json()["error"]["code"] == "unsupported_file"
    assert (await upload(client, kb, "empty.txt", b"")).json()["error"]["code"] == "empty_file"
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    big = await upload(client, kb, "big.txt", b"a" * (1024 * 1024 + 1))
    assert big.json()["error"]["code"] == "file_too_large"
    assert not queued


async def test_duplicate_upload_rejected(client, queued):
    await register(client)
    kb = await make_kb(client)
    assert (await upload(client, kb, "a.txt", b"same content")).status_code == 202
    resp = await upload(client, kb, "b.txt", b"same content")
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "duplicate_document"


async def test_failed_processing_and_reprocess(client, queued, run_queued):
    await register(client)
    kb = await make_kb(client)
    doc = (await upload(client, kb, "blank.txt", b"   \n\n  ")).json()
    await run_queued()
    failed = (await client.get(f"/api/v1/knowledge/documents/{doc['id']}")).json()
    assert failed["status"] == "failed" and "No readable text" in failed["error_message"]
    resp = await client.post(f"/api/v1/knowledge/documents/{doc['id']}/reprocess")
    assert resp.status_code == 202 and resp.json()["status"] == "pending"
    assert queued


async def test_concurrent_processing_runs_once(client, queued, embedder):
    from app.db.session import SessionLocal
    from app.services.document_service import process_document

    await register(client)
    kb = await make_kb(client)
    await upload(client, kb, "c.txt", b"Concurrency test document content.")
    doc_id = queued.pop()

    async def run():
        async with SessionLocal() as s:
            return await process_document(s, doc_id, embedder)

    results = await asyncio.gather(run(), run(), run())
    assert sorted(results) == [False, False, True]


async def test_delete_document_removes_chunks(client, queued, run_queued, db):
    await register(client)
    kb = await make_kb(client)
    doc = (await upload(client, kb, "d.txt", b"Delete me please.")).json()
    await run_queued()
    assert (await client.delete(f"/api/v1/knowledge/documents/{doc['id']}")).status_code == 204
    assert (await client.get(f"/api/v1/knowledge/documents/{doc['id']}")).status_code == 404
    assert (await db.execute(select(func.count()).select_from(DocumentChunk))).scalar_one() == 0


async def test_documents_are_isolated_between_orgs(client_factory, queued):
    a, b = await client_factory(), await client_factory()
    await register(a, org="Alpha")
    await register(b, org="Beta")
    kb_a = await make_kb(a)
    doc = (await upload(a, kb_a, "secret.txt", b"Alpha secret pricing")).json()
    assert (await b.get(f"/api/v1/knowledge/documents/{doc['id']}")).status_code == 404
    assert (await b.delete(f"/api/v1/knowledge/documents/{doc['id']}")).status_code == 404
    assert (await b.get("/api/v1/knowledge/documents")).json()["total"] == 0
    # Uploading into another org's knowledge base is refused.
    assert (await upload(b, kb_a, "x.txt", b"inject")).status_code == 404


async def test_viewer_cannot_upload(client_factory, queued):
    from tests.helpers import last_token_for

    owner = await client_factory()
    data = await register(owner, org="Team")
    org_id = data["memberships"][0]["organization_id"]
    kb = await make_kb(owner)
    await owner.post(f"/api/v1/organizations/{org_id}/invitations", json={"email": "v@example.com", "role": "viewer"})
    viewer = await client_factory()
    await register(viewer, "v@example.com")
    await viewer.post("/api/v1/organizations/invitations/accept",
                      json={"token": last_token_for("v@example.com", "accept-invite")})
    viewer.headers["X-Organization-ID"] = org_id
    assert (await viewer.get("/api/v1/knowledge/documents")).status_code == 200
    assert (await upload(viewer, kb, "v.txt", b"viewer upload")).status_code == 403


async def test_pagination_and_sorting(client, queued):
    await register(client)
    kb = await make_kb(client)
    for i in range(5):
        await upload(client, kb, f"f{i}.txt", f"file {i}".encode())
    params = {"limit": 2, "offset": 2, "sort": "filename"}
    page = (await client.get("/api/v1/knowledge/documents", params=params)).json()
    assert page["total"] == 5 and [d["filename"] for d in page["items"]] == ["f2.txt", "f3.txt"]
    bad = await client.get("/api/v1/knowledge/documents", params={"sort": "password"})
    assert bad.status_code == 422
