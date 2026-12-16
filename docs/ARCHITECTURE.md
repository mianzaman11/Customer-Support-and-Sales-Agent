# Architecture

## Components

```
 Customer's website                       Business team (browser)
 ┌──────────────────┐                     ┌──────────────────────────┐
 │ widget.js        │                     │ React dashboard (SPA)    │
 │ shadow DOM, no   │                     │ HttpOnly cookie session  │
 │ cookies          │                     │ + X-CSRF-Token header    │
 └────────┬─────────┘                     └────────────┬─────────────┘
          │ /api/v1/public/* + X-Visitor-Token          │ /api/v1/*
          ▼                                            ▼
 ┌─────────────────────────────────────────────────────────────────┐
 │ nginx (frontend container): static files, widget.js, /api proxy │
 └───────────────────────────────┬─────────────────────────────────┘
                                 ▼
 ┌─────────────────────────────────────────────────────────────────┐
 │ FastAPI (backend container)                                      │
 │ middleware: request id → public CORS → CORS → security headers   │
 │ routers (api/v1/endpoints) → services → repositories → models    │
 │ GrokService (only place the LLM is called)                      │
 └──────┬──────────────────────┬─────────────────────┬──────────────┘
        ▼                      ▼                     ▼
 PostgreSQL 16 + pgvector   Redis                 Celery worker + beat
 (data, vectors, RLS)       (rate limits,         (document processing,
                            agent cache,          lead analysis, exports,
                            Celery broker)        email, analytics rollup)
```

## Layers in the backend

| Layer | Folder | Responsibility |
|---|---|---|
| Endpoints | `app/api/v1/endpoints/` | HTTP shape only: parse input, check permission, call a service, return a schema |
| Dependencies | `app/core/dependencies.py` | Current user, CSRF check, organization context, permission checks |
| Services | `app/services/` | Business rules and transactions (auth, documents, RAG, conversations, leads, billing…) |
| Repositories | `app/repositories/` | Reusable queries, always filtered by organization |
| Models | `app/models/` | SQLAlchemy 2 typed models |
| Schemas | `app/schemas/` | Pydantic v2 request and response models |
| LLM | `app/llm/`, `app/services/grok_service.py` | Provider protocols, factory, Grok implementation |
| Workers | `app/workers/` | Celery tasks; each runs async code with its own engine |
| Utilities | `app/utils/` | Pagination, idempotency, text extraction and chunking |

Endpoints never touch the LLM or SQL directly for business logic, so the same service code runs
from HTTP requests, Celery tasks and tests.

## Request flow: a customer message from the widget

1. `widget.js` gets a visitor token: `POST /public/agents/{public_key}/sessions`.
2. It sends `POST /public/chat/messages` with `X-Visitor-Token` and an `Idempotency-Key`.
3. `public_chat.py` checks the token, the agent is active, the page's `Origin` is on the agent's allowlist, and per-IP and per-agent rate limits.
4. `run_idempotent` makes a retried send return the first result instead of creating a second message.
5. `ConversationService.handle_customer_message` saves the customer message, enforces the plan's monthly limits, and applies handoff rules to the message.
6. If the AI may answer, `RAGService` embeds the question, retrieves the nearest chunks from the agent's knowledge bases with pgvector, builds the prompt and calls `GrokService`.
7. The answer is checked (citations, money figures that do not appear in the sources), stored with sources, confidence, tokens and latency, and returned.
8. After the commit, a Celery task analyses the conversation for buying signals and updates the lead.
9. If a human takes over, the widget polls `GET /public/chat/conversations/{id}/messages` for replies.

## Background jobs

| Task | Trigger | File |
|---|---|---|
| `documents.process` | upload, reprocess | `app/workers/document_tasks.py` |
| `leads.analyze` | each customer message | `app/workers/lead_tasks.py` |
| `exports.leads` | "Export CSV" | `app/workers/export_tasks.py` |
| `email.send` | verification, reset, invitation | `app/workers/email_tasks.py` |
| `analytics.aggregate_daily` | Celery beat, hourly | `app/workers/analytics_tasks.py` |
| `maintenance.purge_idempotency_keys` | Celery beat, every 6 hours | `app/workers/analytics_tasks.py` |

Tasks acknowledge late (`task_acks_late`) so a crashed worker's task is redelivered, and each task
is safe to run twice: document processing claims the row atomically, lead analysis upserts one
lead per conversation, and exports are keyed by job id.

## Frontend

```
frontend/src/
  api/          client.ts (axios, CSRF, org header, refresh), endpoints.ts, types.ts
  context/      AuthContext (user, memberships, current org, role checks), ToastContext
  components/   ui/ (cards, tables, badges, modal…), layout/ (public, app shell, route guards), chat/
  pages/        public/, auth/, app/ (one file per dashboard page; lazy-loaded)
  styles/       global.css (tokens), components.css
frontend/widget/  widget.ts, api.ts, styles.ts → dist/widget.js
```

The design uses only black, white and greys. Status is shown with fill and weight
(solid black, light grey, outline) instead of colour.
