# Engineering concepts, with pointers into the code

Each section says what the idea is, why this project needs it, and where to read the code.
Paths are relative to the repository root.

## Architecture

**Layered architecture (endpoints → services → repositories → models).** Keeps HTTP details, business
rules and SQL apart, so the same rules run from requests, background jobs and tests.
`backend/app/api/v1/endpoints/`, `backend/app/services/`, `backend/app/repositories/`, `backend/app/models/`.

**Dependency injection.** FastAPI `Depends` supplies the database session, the current user, the
organization context and the AI providers. Tests swap the providers for fakes without touching app code.
`backend/app/core/dependencies.py`, `backend/app/llm/factory.py:13`, `backend/tests/conftest.py`.

**Provider abstraction (strategy pattern).** `LLMProvider` and `EmbeddingProvider` are protocols; Grok,
fastembed and xAI embeddings are interchangeable implementations. `backend/app/llm/base.py:72`.

**Application factory and middleware chain.** `create_app()` builds the app and adds middleware in a
deliberate order (request id outermost so every log line and error has it). `backend/app/main.py`.

**Configuration from the environment.** One typed `Settings` object, validated at startup, including
production safety checks. `backend/app/core/config.py`.

## Data

**Multi-tenancy with a shared schema.** Every tenant row has `organization_id`; the verified
organization travels with the request. `resolve_org_context`, `backend/app/core/dependencies.py:87`.

**Row-Level Security.** The database itself refuses other tenants' rows; the tenant is set per
transaction by an `after_begin` listener. `backend/app/db/session.py:44`,
`backend/migrations/versions/20261216_ca7957ca2b01_row_level_security.py`.

**Migrations.** Alembic with async engine; enums as `VARCHAR + CHECK`; named constraints.
`backend/migrations/`, `backend/app/db/base.py`.

**Transactions and atomicity.** Sign-up creates the user, organization, membership and subscription in
one transaction; a failure leaves nothing behind (`test_registration_is_atomic`).
`backend/app/services/auth_service.py:68`.

**Upserts for concurrency-safe counters.** `INSERT … ON CONFLICT DO UPDATE` instead of read-then-write:
usage counters (`backend/app/services/plan_service.py:47`), leads (`backend/app/services/lead_service.py:98`),
daily metrics (`backend/app/services/analytics_service.py:53`).

**Row locks and atomic claims.** `SELECT … FOR UPDATE` serializes refresh-token rotation and conversation
state changes (`backend/app/services/auth_service.py:123`, `backend/app/services/conversation_service.py:54`);
documents are claimed with a conditional update so only one worker processes each
(`backend/app/repositories/document_repository.py:47`).

**Vector search.** pgvector column with an HNSW index and cosine distance, filtered by tenant and
knowledge base. `backend/app/models/document.py`, `backend/app/services/rag_service.py:94`.

**Pagination, sorting and filtering.** Limit/offset with an allow-list for sort fields, so users cannot
sort by arbitrary columns. `backend/app/utils/pagination.py`.

## Reliability

**Idempotency keys.** A retried request returns the first response instead of repeating side effects.
The key is reserved with a unique constraint in its own session, the stored response is replayed, and a
failed request releases its key. `backend/app/utils/idempotency.py:60`.

**Idempotent webhooks.** Each provider event id is inserted with `ON CONFLICT DO NOTHING` in the same
transaction as the plan change, so duplicate deliveries apply once.
`backend/app/services/subscription_service.py:64`.

**Background jobs.** Slow work (text extraction, embeddings, lead analysis, exports, email) runs in
Celery so requests stay fast. Tasks acknowledge late and are safe to repeat. Work is enqueued only after
the database commit, so a worker never looks for a row that does not exist yet.
`backend/app/workers/`, `backend/app/services/lead_service.py:41`.

**Retries with exponential backoff and jitter.** Only temporary AI errors are retried; permanent ones
fail fast. `with_retries`, `backend/app/services/grok_service.py:61`.

**Timeouts.** Each AI attempt has a deadline; the chat degrades to a helpful message and, if configured,
a human handoff. `backend/app/services/conversation_service.py:86`.

**Health checks.** Liveness and readiness endpoints used by Docker. `backend/app/api/v1/endpoints/health.py`.

## Security

**Password hashing with Argon2id.** `backend/app/core/security.py:22`.

**Short access tokens and rotating refresh tokens with reuse detection.**
`backend/app/services/auth_service.py:121`.

**HttpOnly cookies and double-submit CSRF.** `backend/app/core/cookies.py`, `verify_csrf` at
`backend/app/core/dependencies.py:31`, `frontend/src/api/client.ts`.

**Role-based access control.** A permission map and one dependency per endpoint.
`backend/app/core/permissions.py:36`, `require` at `backend/app/core/dependencies.py:136`.

**Rate limiting and lockout.** Redis fixed windows. `backend/app/core/rate_limit.py:10`.

**HMAC signatures with timestamps.** Webhook payloads are signed and replay-limited.
`verify_signature`, `backend/app/services/payments.py:43`.

**Prompt-injection containment.** Delimited, escaped documents and a fixed policy above everything else.
`backend/app/services/rag_service.py:54` and `:79`.

**Secure headers, CORS split and CSP.** `backend/app/middleware/security_headers.py`,
`backend/app/middleware/public_cors.py`, `frontend/nginx.conf`.

## AI

**Retrieval-augmented generation.** Retrieve relevant chunks, put them in the prompt, answer only from
them, cite them. `backend/app/services/rag_service.py:88`.

**Chunking with overlap.** Keeps context that straddles a boundary. `backend/app/utils/text_processing.py:99`.

**Output verification.** Money figures and lead details are checked against sources and the customer's
own words instead of trusting the model. `RAGService.check_figures`, `verify_signals` at
`backend/app/services/lead_scoring.py:54`.

**Structured output.** Grok returns `LeadSignals` validated by Pydantic. `backend/app/services/lead_scoring.py:20`.

**Explainable scoring.** Every point in a lead score is listed with its reason.
`score_signals`, `backend/app/services/lead_scoring.py:85`.

**Usage and cost tracking.** One `llm_usage` row per call. `backend/app/services/llm_usage_service.py`.

## Performance

**Async I/O end to end.** asyncpg, async SQLAlchemy, async Redis, async xAI client; blocking file work
moves to threads (`asyncio.to_thread`, `backend/app/services/job_service.py:55`).

**Cache-aside with invalidation.** Agent configuration for widget traffic is cached in Redis and
invalidated on update or key rotation. `backend/app/services/agent_service.py:170` and `:174`.

**Pre-aggregation.** Hourly rollups into `daily_metrics` keep analytics fast.
`backend/app/services/analytics_service.py:46`.

**Code splitting.** Dashboard pages load on demand, so the public site never downloads the chart library.
`frontend/src/App.tsx`.

## Observability

**Request ids and structured logs.** Every request gets an id, returned in `X-Request-ID` and in errors,
and every log line is JSON with secrets redacted. `backend/app/middleware/request_id.py:16`,
`backend/app/core/logging.py`.

**One error shape.** `AppError` subclasses map to HTTP status codes and stable error codes.
`backend/app/core/exceptions.py:21`.

## Frontend

**One HTTP client with interceptors.** Adds CSRF and organization headers, refreshes the session once for
all waiting requests, normalizes errors. `frontend/src/api/client.ts`.

**Context for session state, route guards for access.** `frontend/src/context/AuthContext.tsx`,
`frontend/src/components/layout/ProtectedRoute.tsx`.

**Form validation that mirrors the server.** zod schemas with react-hook-form.
`frontend/src/pages/auth/passwordRules.ts`.

**Polling for near-real-time updates.** Document status, export jobs, open conversations and the widget's
human replies. `useInterval`, `frontend/src/hooks/useAsync.ts`.

**Isolation of embedded UI.** The widget lives in a shadow root and writes text with `textContent`.
`frontend/widget/widget.ts`.
