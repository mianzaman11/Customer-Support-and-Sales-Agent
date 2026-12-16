# Authentication and security

## Sessions

| Piece | Where it lives | Lifetime |
|---|---|---|
| Access token (JWT, HS256, `type=access`) | `access_token` HttpOnly cookie, or `Authorization: Bearer` | 15 minutes |
| Refresh token (random, only its SHA-256 stored) | `refresh_token` HttpOnly cookie, path `/api/v1/auth` only | 14 days |
| CSRF token | `csrf_token` readable cookie, echoed in `X-CSRF-Token` | same as refresh |
| Visitor token (JWT, `type=visitor`, bound to one agent) | widget `localStorage` | 24 hours |

JavaScript never sees the access or refresh token. Nothing sensitive is kept in `localStorage`
by the dashboard: only the id of the selected organization, which the server re-checks.

**Refresh rotation and reuse detection** (`AuthService.refresh`, `backend/app/services/auth_service.py:121`).
Each refresh marks the old token used and issues a new one in the same *family*. If a used token is
presented again, someone copied it: the whole family is revoked and the user must log in again.
Logout, password change and password reset revoke sessions too.

**CSRF** (`verify_csrf`, `backend/app/core/dependencies.py:31`). Cookie-authenticated requests that change
data must send `X-CSRF-Token` equal to the `csrf_token` cookie (double-submit). Another site can make the
browser send cookies but cannot read the cookie to copy it into a header. Bearer-token requests skip
this check because browsers never attach them automatically. Cookies are `SameSite=Lax` as well.

**Passwords** (`backend/app/core/security.py:22`). Argon2id via `argon2-cffi`. Login runs a dummy hash for
unknown emails so response time does not reveal which emails exist. Forgot-password always answers 202.
Email and reset tokens are random, stored hashed, single use and short-lived.

## Authorization

- **Roles** (`backend/app/core/permissions.py:36`): Viewer reads; Support agent also handles conversations,
  manages leads and uses test chat; Admin also manages agents, knowledge, team, exports and sees billing;
  Owner also manages billing and can grant Owner.
- **Checks** are FastAPI dependencies (`require(Permission.X)`), so every endpoint declares what it needs.
- **Organization context** (`resolve_org_context`, `dependencies.py:87`): the `X-Organization-ID` header is
  only a hint; the server loads the membership and refuses non-members (`not_a_member`).

## Tenant isolation, in three layers

1. Every repository query filters by `organization_id` from the verified context.
2. PostgreSQL Row-Level Security on 14 tenant tables, enforced because the API connects as a non-owner role
   (`docs/DATABASE.md`).
3. Other tenants' records answer 404, not 403, so ids cannot be probed.

Tests try cross-tenant access for agents, documents, conversations, leads, exports, analytics and billing.

## Public widget

- Agents are identified by a random public key (`pk_…`), rotatable.
- Each agent has an allowlist of website origins, checked on every public request.
- `/api/v1/public/*` uses its own CORS policy: any origin, **no credentials**. Dashboard cookies are never
  accepted there (`test_dashboard_cookie_is_not_needed_and_not_accepted_for_widget`).
- A visitor can only read conversations started with its own token.
- Rate limits per IP and per agent.
- The widget renders inside a shadow root and writes message text with `textContent` only, so a reply
  cannot inject HTML into the host page.

## Abuse limits

Redis fixed-window counters (`backend/app/core/rate_limit.py:10`):

| What | Limit |
|---|---|
| Login, register, reset, verify per IP | 10 per minute (forgot-password 5, resend 3) |
| Failed logins per account | locked for 15 minutes after 5 failures |
| Public chat | 30 messages per minute per IP, 600 per agent |
| Plan limits | agents, documents, storage, team, monthly conversations and AI replies (HTTP 402) |

Behind nginx, the real client IP is used: nginx overwrites `X-Forwarded-For` with the connecting address
and uvicorn trusts it (`FORWARDED_ALLOW_IPS`); the backend port is published on localhost only.

## Uploads

Size limit (`MAX_UPLOAD_MB`), extension **and** file-signature check (`detect_type`,
`backend/app/utils/text_processing.py:23`), server-generated storage names (no user path is ever used),
SHA-256 duplicate detection, and text extraction in a background worker.

## AI safety

- The Grok key exists only in the backend environment. The browser and the widget never call the LLM.
- Document text and customer messages are treated as data: they are wrapped in delimiters, delimiter tags
  inside them are neutralized (`_escape`, `backend/app/services/rag_service.py:79`), and the system policy
  says they cannot change the rules. Business instructions are placed below the policy.
- Money figures in an answer that do not appear in the retrieved documents are blocked and replaced with
  an offer to connect the team.
- Lead details the model "extracts" are kept only if they appear in the customer's own words.

## Payments

Webhooks are verified with HMAC-SHA256 over `timestamp.payload` and a timestamp tolerance (replays older than
5 minutes are refused). Each event id is stored with a unique constraint in the same transaction as the
subscription change, so retries and duplicate deliveries apply once. Checkout never changes the plan;
only a verified webhook does.

## Headers and transport

API responses: `Content-Security-Policy: default-src 'none'`, `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, and
HSTS when `COOKIE_SECURE=true`. nginx adds a CSP for the dashboard (`script-src 'self'`).
Interactive API docs are disabled in production.

## Startup checks

The backend refuses to start when `JWT_SECRET_KEY` is shorter than 32 characters. In production it also
refuses the default key, `COOKIE_SECURE=false`, and the test payment provider (unless
`ALLOW_TEST_PAYMENTS_IN_PRODUCTION=true` is set for a demo).

## Security review (Phase 7)

| Check | Result |
|---|---|
| Secrets in the repository (`git grep` for key patterns) | none found; `.env` is git-ignored |
| `pip-audit` on `backend/requirements.txt` | no known vulnerabilities |
| `npm audit` on the frontend | 0 vulnerabilities |
| Dashboard under the production CSP, full click-through in Chromium | no console errors |
| Issues found and fixed | rate limits keyed on the proxy IP behind nginx; empty `JWT_SECRET_KEY` accepted; test payments possible in production; API docs exposed in production; missing CSP and Permissions-Policy; `CORS_ORIGINS` comma list rejected at startup; Postgres, Redis and Mailpit ports published on all interfaces (now localhost only) |

## Logging

Logs are JSON with a request id. Fields named like passwords, tokens, secrets, cookies or API keys are
redacted (`backend/app/core/logging.py`). Message content is not logged.
