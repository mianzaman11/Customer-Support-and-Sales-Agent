# Database

PostgreSQL 16 with the `vector` extension. Every table uses a UUID primary key. Migrations live in
`backend/migrations/versions/`:

- `20261216_062d58ff0d09_initial_schema.py`: all tables, constraints, indexes, the HNSW vector index.
- `20261216_ca7957ca2b01_row_level_security.py`: Row-Level Security policies.

Enums are stored as `VARCHAR` with a `CHECK` constraint (`app/models/types.py`), which keeps
migrations simple when a value is added. Constraint names follow one naming convention
(`app/db/base.py`) so Alembic autogenerate stays stable.

## Tables

| Table | Purpose | Key constraints |
|---|---|---|
| `users` | People who log in. Argon2id password hash, verified flag | unique email |
| `refresh_tokens` | Hashed refresh tokens with `family_id`, `used_at`, `revoked_at` | unique token hash |
| `auth_action_tokens` | Hashed one-time tokens for email verification and password reset | single use, expiry |
| `organizations` | Tenants | unique slug |
| `memberships` | User ↔ organization with a role | unique (user, organization) |
| `invitations` | Pending invites, hashed token, role, expiry | |
| `subscriptions` | One per organization: plan, status, provider ids, period end | unique organization |
| `usage_counters` | Monthly counters (conversations, AI messages) | unique (organization, metric, period) |
| `webhook_events` | Every processed payment webhook | unique (provider, event_id) |
| `knowledge_bases` | Named document collections | |
| `documents` | Uploaded files: name, type, size, sha256, status, error, chunk count | unique (knowledge base, sha256) |
| `document_chunks` | Text chunks with `embedding VECTOR(384)` | HNSW index, cosine ops |
| `agents` | Agent configuration, JSONB lead and handoff settings, allowed origins, public key | unique public key |
| `agent_knowledge_bases` | Agent ↔ knowledge base link table | composite primary key |
| `conversations` | Channel, status, `ai_enabled`, assignee, handoff reason, visitor id | index (org, status, last_message_at) |
| `messages` | Role, content, sources, confidence, tokens, latency | index (conversation, created_at) |
| `conversation_notes` | Internal notes | |
| `leads` | Contact fields, score, temperature, status, breakdown, signals | unique conversation |
| `lead_notes` | Notes on a lead | |
| `llm_usage` | One row per LLM call: model, tokens, latency, cost, success | |
| `daily_metrics` | Pre-aggregated analytics | unique (organization, day, metric) |
| `background_jobs` | Export jobs: status, result path, error | |
| `idempotency_records` | Stored responses for idempotent requests | unique (scope, key) |

All tenant data rows carry `organization_id` with `ON DELETE CASCADE`, so deleting an
organization removes its data. References to users use `ON DELETE SET NULL` so history survives
when a person leaves.

## Row-Level Security

The API connects as `app_user`, a role that is not a superuser and does not own the tables, so
PostgreSQL enforces RLS on it. Fourteen tenant tables have a policy like:

```sql
USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
```

The organization is set per transaction:

1. `set_tenant()` (`app/core/dependencies.py`) stores the verified organization id in `session.info`.
2. An `after_begin` listener (`app/db/session.py`, `_apply_tenant`) runs
   `SELECT set_config('app.current_org_id', :org, true)` at the start of every transaction.

`true` makes the setting transaction-local, so a pooled connection can never carry one tenant's
id into another request. A test (`test_tenant_setting_never_leaks_between_sessions`) checks this.
Application queries also filter by `organization_id` explicitly; RLS is the second wall.

Migrations run as the superuser (`MIGRATION_DATABASE_URL`).
