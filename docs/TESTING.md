# Testing

## Running

```bash
# Backend: needs PostgreSQL 16 + pgvector and Redis (CI starts both as services)
cd backend
pytest -q
ruff check app tests migrations

# Frontend
cd frontend
npm run typecheck
npm test
npm run build && npm run build:widget
```

The backend tests create a fresh schema with the real Alembic migrations, connect as the non-superuser
`app_user` so Row-Level Security is active, and clear tables and Redis between tests. The LLM and the
embedder are replaced with fakes through FastAPI dependency overrides (`tests/fakes.py`), so tests are
fast, free and deterministic. Celery tasks are captured and run inline where a test needs them.

## Latest results (16 December 2026)

| Suite | Result |
|---|---|
| Backend `pytest` | **125 passed** in about 40 s |
| Backend `ruff` | clean |
| Alembic upgrade → downgrade → upgrade, `alembic check` | passed |
| Frontend `tsc --noEmit` | clean |
| Frontend `vitest` | **13 passed** |
| Frontend production build and widget build | passed (widget 8 KB) |
| `pip-audit`, `npm audit` | no known vulnerabilities |
| Manual end-to-end in Chromium (Playwright) | sign-up, knowledge base upload, agent creation, every dashboard page, test checkout and plan upgrade, mobile layout, widget on a separate origin; no console errors under the production CSP |

GitHub Actions (`.github/workflows/ci.yml`) runs the backend and frontend jobs on every push.

## What the backend tests cover

| File | Tests | Covers |
|---|---|---|
| `test_auth.py` | 16 | Argon2id, register is atomic, login, bearer and cookie auth, CSRF, lockout, IP rate limit, refresh rotation and reuse detection, logout, password change and reset, email verification |
| `test_tenancy.py` | 10 | organizations, invitations, roles, last owner, plan team limit, RLS hides other tenants, tenant setting never leaks between pooled sessions |
| `test_knowledge_base.py` | 10 | TXT and PDF upload and processing, bad files, duplicates, failed processing and retry, concurrent processing runs once, deletion removes chunks, isolation, viewer cannot upload, pagination |
| `test_rag.py` | 8 | ranking, org and threshold scoping, grounded answers with sources, invented price blocked, real price allowed, no-context flag, prompt injection in documents, instructions below policy |
| `test_chat.py` | 11 | replies with sources and history, idempotent and concurrent sends, failure releases the key, handoff triggers, AI errors handled, closed conversations, monthly limit, filters, cross-org chat refused |
| `test_public_widget.py` | 8 | full widget flow, origin allowlist, CORS preflight, visitor isolation, bad tokens and inactive agents, public handoff and close, rate limit, dashboard cookies not accepted |
| `test_leads.py` | 8 | explainable configurable scoring, invented contact details dropped, one lead per conversation, small talk, regex fallback, notes, filters, CSV export, background export, isolation |
| `test_handoff.py` | 5 | rule set, full lifecycle, human reply takes over, assignment rules, cross-org take-over refused |
| `test_subscriptions.py` | 9 | public plans, free plan on sign-up, checkout does not change plan, webhook signatures, replay and concurrency idempotency, lifecycle events, upgraded limits, owner-only billing, checkout idempotency |
| `test_grok_service.py` | 8 | content and usage, retry on temporary errors, no retry on permanent errors, give up after max retries, timeouts, structured output, missing key, cost estimate |
| `test_agents.py` | 6 | CRUD, validation, cannot attach another org's knowledge base, isolation, plan limit, cache invalidation |
| `test_analytics.py` | 4 | overview matches the database, aggregated series, lead breakdown and isolation, invalid range |
| `test_security.py` | 4 | security headers, 500 errors do not leak internals, other org cannot read or download an export, forged organization header refused |
| `test_config.py` | 5 | `CORS_ORIGINS` formats, production safety checks, weak JWT secret refused |
| `test_schema.py` | 5 | tables, vector extension, unique membership, rollback leaves no partial rows, enum check constraints |
| `test_text_processing.py` | 5 | file type detection by content, PDF/DOCX extraction, cleaning, chunk sizes and overlap |
| `test_health.py` | 3 | liveness, readiness, error shape |

Frontend tests: UI components (badge levels, pagination, modal, usage bar), formatting and plan helpers,
the login flow (redirect when signed out, validation, organization selection), and the widget client
(session reuse, token refresh on 401, error messages).

## Not covered by automated tests

- Calls to the real Grok API and the real embedding model (both need network access and a key).
- Stripe's live API (the Stripe provider is exercised through signed webhook payloads).
- Building the Docker images (the sandbox could not pull from Docker Hub).
