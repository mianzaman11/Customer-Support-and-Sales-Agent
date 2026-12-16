# AI Customer Support & Sales Agent

A multi-tenant SaaS platform where a business uploads its own documents, creates an AI agent
that answers customers from those documents (and only those documents), puts the agent on its
website with one script tag, collects and scores sales leads, and hands difficult conversations
to a human team.

The AI model is **Grok** (xAI), called only from the backend through a single service
(`backend/app/services/grok_service.py`). Answers are grounded with retrieval-augmented
generation over PostgreSQL + pgvector.

## What it does

| Area | What you get |
|---|---|
| Accounts and teams | Sign-up, login, email verification, password reset, organizations, invitations, four roles (Owner, Admin, Support agent, Viewer) |
| Knowledge base | Upload PDF, DOCX, TXT and Markdown files; background text extraction, chunking and embedding; status tracking; retry; semantic search |
| AI agents | Name, business name, tone, languages, business instructions, linked knowledge bases, lead and handoff rules, website allowlist, public key, embed snippet |
| Chat | Dashboard test chat and a website widget; answers cite sources; refuses to invent prices, specs or policies; idempotent sends |
| Leads | Buying signals extracted from the conversation, checked against what the customer actually typed, scored with an explainable breakdown (cold / warm / hot), notes, status, CSV export as a background job |
| Human handoff | Customer request, sensitive keywords, low confidence and repeated misses move the chat to a human; the AI stays silent until a team member gives it back |
| Analytics | Conversations, handoffs, leads, AI latency, confidence, tokens and cost per day |
| Billing | Free, Starter, Professional, Business plans with enforced limits; Stripe or a built-in test provider; signed, idempotent webhooks |

## Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL 16 + pgvector, Redis, Celery, PyJWT, Argon2, Pytest
- **AI:** Grok through the official `xai-sdk`; local `BAAI/bge-small-en-v1.5` embeddings via fastembed (or xAI embeddings)
- **Frontend:** React 19 + TypeScript, React Router, Axios, react-hook-form + zod, Recharts, Vitest. A plain-black-and-white design, no gradients.
- **Widget:** framework-free TypeScript in a shadow root, built to one 8 KB file (`widget.js`)
- **Infrastructure:** Docker, docker-compose, nginx, GitHub Actions CI

## Quick start (Docker)

```bash
cp .env.example .env
# Required: set JWT_SECRET_KEY (32+ characters) and APP_DB_PASSWORD.
python -c "import secrets; print(secrets.token_urlsafe(48))"
# Optional for real AI answers: set GROK_API_KEY (https://console.x.ai)

docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:8080 | Website and dashboard |
| http://localhost:8080/api/v1/docs | Interactive API docs (off in production) |
| http://localhost:8025 | Mailpit, catches verification and invitation emails |

The first document upload downloads the embedding model (about 130 MB) into the `models` volume.

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, request flow, folder layout, background jobs |
| [docs/DATABASE.md](docs/DATABASE.md) | Tables, relationships, indexes, Row-Level Security |
| [docs/API.md](docs/API.md) | Every endpoint, error format, pagination, idempotency |
| [docs/SECURITY.md](docs/SECURITY.md) | Authentication, CSRF, RBAC, tenant isolation, rate limits, headers, review results |
| [docs/AI_AND_RAG.md](docs/AI_AND_RAG.md) | Grok integration, embeddings, retrieval, anti-hallucination rules, lead scoring, handoff rules |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Docker services, environment variables, production checklist, Stripe |
| [docs/TESTING.md](docs/TESTING.md) | How to run tests, what they cover, latest results |
| [docs/CONCEPTS.md](docs/CONCEPTS.md) | The engineering concepts used, each pointing at the code that implements it |

## Development without Docker

```bash
# Backend (needs PostgreSQL 16 with pgvector and Redis running locally)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload
celery -A app.workers.celery_app worker -l info   # second terminal

# Frontend
cd frontend
npm install
npm run dev            # http://localhost:5173, proxies /api to :8000
npm run build:widget   # builds dist/widget.js
```

## Tests

```bash
cd backend && pytest -q          # 125 tests, real PostgreSQL + Redis, fake LLM and embedder
cd frontend && npm test          # 13 tests
```

See [docs/TESTING.md](docs/TESTING.md) for coverage and the latest results.

## Git workflow

`main` holds released code, `dev` integrates finished features, and each feature was built on
its own `feature/*` branch and merged into `dev` with a merge commit:

project-setup → database-architecture → authentication → tenant-management → grok-integration →
knowledge-base → rag-engine → agent-management → chat-system → lead-management → human-handoff →
analytics-dashboard → subscription-management → frontend-dashboard → testing-and-security.
`dev` was merged into `main` once everything passed.

## Known limitations

- Real Grok answers were not exercised in the development sandbox (no API key there); the Grok
  service is covered by tests against a fake xAI client. Run with `GROK_API_KEY` set to try it.
- The local embedding model cannot be downloaded inside the sandbox, so tests use a deterministic
  fake embedder. Retrieval quality with the real model should be checked on your own documents.
- The widget polls every 4 seconds for human replies instead of using WebSockets or SSE.
- Analytics are aggregated hourly into `daily_metrics`; today's numbers come from live queries.
- Scanned PDFs (images only) have no extractable text; there is no OCR.
- Answers are English-first. Other languages work if Grok handles them, but prompts, money
  detection and keyword rules were written and tested in English.
- The Docker images were not built inside the sandbox (Docker Hub was rate-limited); the stack
  was run with the same commands outside containers, with nginx serving the production build.
