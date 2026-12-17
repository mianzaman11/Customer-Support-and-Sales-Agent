import os

os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://app_user:app_user@localhost:5432/saas_test")
os.environ.setdefault("MIGRATION_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/saas_test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("EMAIL_ENABLED", "false")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault("STORAGE_DIR", "/tmp/support-agent-test-storage")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-long-enough-for-hs256-signing")

import asyncio  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.redis import get_redis  # noqa: E402
from app.db.session import SessionLocal, build_engine, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run_migrations() -> None:
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "migrations"))
    cfg.attributes["database_url"] = settings.migration_database_url
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
async def admin_engine():
    """Superuser connection for schema setup and cleanup. The app itself runs as app_user."""
    eng = build_engine(settings.migration_database_url, null_pool=True)
    yield eng
    await eng.dispose()


@pytest.fixture(scope="session", autouse=True)
async def database(admin_engine):
    async with admin_engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.execute(text("GRANT USAGE ON SCHEMA public TO app_user"))
    await asyncio.to_thread(_run_migrations)
    async with admin_engine.begin() as conn:
        await conn.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_user"))
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean_state(database, admin_engine):
    yield
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with admin_engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    await get_redis().flushdb()


@pytest.fixture
async def db():
    async with SessionLocal() as session:
        yield session


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
def clear_outbox():
    from app.services import email_service

    email_service.outbox.clear()
    yield


@pytest.fixture
async def client_factory():
    clients: list[AsyncClient] = []

    async def make() -> AsyncClient:
        c = AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test")
        clients.append(c)
        return c

    yield make
    for c in clients:
        await c.aclose()


@pytest.fixture
def queued(monkeypatch):
    """Captures documents queued for processing instead of sending them to Celery."""
    from app.services import document_service

    ids: list = []
    monkeypatch.setattr(document_service, "enqueue_processing", lambda doc_id: ids.append(doc_id))
    return ids


@pytest.fixture
def embedder():
    from tests.fakes import FakeEmbeddingProvider

    return FakeEmbeddingProvider()


@pytest.fixture
async def run_queued(queued, embedder):
    """Processes every queued document the way the worker would."""
    from app.services.document_service import process_document

    async def run() -> None:
        while queued:
            doc_id = queued.pop(0)
            async with SessionLocal() as session:
                await process_document(session, doc_id, embedder)

    return run


@pytest.fixture
def fake_llm():
    from tests.fakes import FakeLLM

    return FakeLLM()


@pytest.fixture(autouse=True)
def ai_overrides(fake_llm, embedder):
    """Every API test uses fake AI providers; nothing reaches xAI or downloads a model."""
    from app.llm.factory import get_embedding_provider, get_llm_provider

    app.dependency_overrides[get_llm_provider] = lambda: fake_llm
    app.dependency_overrides[get_embedding_provider] = lambda: embedder
    yield
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def lead_queue(monkeypatch):
    """Captures conversations queued for lead analysis (the worker is not running in tests)."""
    from app.services import conversation_service

    ids: list = []
    monkeypatch.setattr(conversation_service, "enqueue_lead_analysis", lambda cid: ids.append(cid))
    return ids


@pytest.fixture
async def run_leads(lead_queue, fake_llm):
    from app.services.lead_service import analyze_conversation

    async def run():
        results = []
        for cid in dict.fromkeys(lead_queue):
            async with SessionLocal() as session:
                results.append(await analyze_conversation(session, cid, fake_llm))
        lead_queue.clear()
        return results

    return run


@pytest.fixture(autouse=True)
def export_queue(monkeypatch):
    from app.services import job_service

    ids: list = []
    monkeypatch.setattr(job_service, "enqueue_lead_export", lambda jid: ids.append(jid))
    return ids
