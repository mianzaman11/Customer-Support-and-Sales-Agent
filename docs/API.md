# API

Base path: `/api/v1`. Interactive docs at `/api/v1/docs` outside production.

## Conventions

**Authentication.** The dashboard uses HttpOnly cookies set by `/auth/login` and `/auth/register`.
Requests that change data must also send `X-CSRF-Token` with the value of the readable
`csrf_token` cookie. API clients may instead send `Authorization: Bearer <access token>`, which
needs no CSRF header.

**Organization.** Organization-scoped endpoints read `X-Organization-ID`. The backend checks that
the user is a member and uses the membership's role. `/organizations/{id}/…` routes take the id
from the path instead.

**Errors.** Every error has one shape:

```json
{"error": {"code": "plan_limit_reached", "message": "Your plan allows 1 agent.", "details": null, "request_id": "4f1c…"}}
```

| Status | Code examples |
|---|---|
| 400 | `bad_request`, `invalid_payload` (webhooks) |
| 401 | `not_authenticated`, `invalid_credentials`, `token_expired`, `refresh_token_reused`, `invalid_visitor_token`, `invalid_signature` (webhooks) |
| 402 | `plan_limit_reached` |
| 403 | `permission_denied`, `csrf_failed`, `not_a_member`, `origin_not_allowed` |
| 404 | `not_found` (also used for other organizations' data, so ids cannot be probed) |
| 409 | `conflict`, `email_taken`, `duplicate_document`, `request_in_progress` (idempotent request still running) |
| 422 | `validation_error` (details list the failing fields), `unsupported_file`, `file_too_large`, `last_owner`, `idempotency_key_reused` |
| 429 | `rate_limited`, `account_locked` (both with `Retry-After`) |
| 502 / 504 | `external_service_error`, `timeout` (AI or payment provider problems) |
| 500 | `internal_error` (no internals are returned; use `request_id` to find the log line) |

Every response carries `X-Request-ID`.

**Pagination.** List endpoints take `limit` (1–100, default 20), `offset`, `sort` (a field name,
`-` prefix for descending, from an allow-list), `date_from`, `date_to`, and return
`{items, total, limit, offset}`.

**Idempotency.** `POST /chat/messages`, `POST /public/chat/messages` and `POST /billing/checkout`
accept `Idempotency-Key`. A retry with the same key and body returns the stored response; the
same key with a different body returns 422; a retry while the first is still running returns 409.

## Endpoints

Role column: the lowest role allowed (Viewer < Support agent < Admin < Owner).

### Health
| Method | Path | Notes |
|---|---|---|
| GET | `/health/live` | process is up |
| GET | `/health/ready` | database and Redis reachable |

### Auth
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/register` | creates user, organization (Owner) and free subscription in one transaction |
| POST | `/auth/login` | rate limited per IP, account lockout after repeated failures |
| POST | `/auth/refresh` | rotates the refresh token; reuse revokes the session family |
| POST | `/auth/logout` | revokes the refresh token, clears cookies |
| GET | `/auth/me` | user and memberships |
| POST | `/auth/change-password` | revokes other sessions |
| POST | `/auth/forgot-password` | always 202, never reveals whether the email exists |
| POST | `/auth/reset-password` | one-time token |
| POST | `/auth/verify-email` | one-time token |
| POST | `/auth/resend-verification` | |

### Organizations and team
| Method | Path | Role |
|---|---|---|
| GET, POST | `/organizations` | any user |
| GET | `/organizations/{id}` | Viewer |
| PATCH | `/organizations/{id}` | Admin |
| GET | `/organizations/{id}/members` | Viewer |
| PATCH, DELETE | `/organizations/{id}/members/{member_id}` | Admin (only an Owner can grant or change Owner; the last Owner cannot leave) |
| GET, POST | `/organizations/{id}/invitations` | Admin |
| DELETE | `/organizations/{id}/invitations/{invitation_id}` | Admin |
| POST | `/organizations/invitations/accept` | signed-in user whose email matches the invite |

### Knowledge base
| Method | Path | Role |
|---|---|---|
| GET | `/knowledge/bases` | Viewer |
| POST, PATCH, DELETE | `/knowledge/bases[/{id}]` | Admin |
| POST | `/knowledge/documents` | Admin. multipart `file` + `knowledge_base_id`; 202, processed in the background |
| GET | `/knowledge/documents` | Viewer. filters `knowledge_base_id`, `status`, `search` |
| GET, DELETE | `/knowledge/documents/{id}` | Viewer / Admin |
| POST | `/knowledge/documents/{id}/reprocess` | Admin |
| POST | `/knowledge/search` | Viewer. semantic search across the organization |

### Agents
| Method | Path | Role |
|---|---|---|
| GET | `/agents`, `/agents/{id}` | Viewer |
| POST, PATCH, DELETE | `/agents[/{id}]` | Admin |
| POST | `/agents/{id}/rotate-key` | Admin. new public key; the old widget snippet stops working |

### Chat and conversations
| Method | Path | Role |
|---|---|---|
| POST | `/chat/messages` | Support agent. dashboard test chat |
| GET | `/conversations` | Viewer. filters `status`, `agent_id`, `channel`, `assigned_to_me`, `search` |
| GET | `/conversations/{id}` | Viewer. includes messages |
| POST | `/conversations/{id}/handoff` | Support agent |
| POST | `/conversations/{id}/take-over` | Support agent. AI turns off, you are assigned |
| POST | `/conversations/{id}/messages` | Support agent. human reply |
| POST | `/conversations/{id}/assign` | Support agent |
| POST | `/conversations/{id}/reactivate-ai` | Support agent |
| POST | `/conversations/{id}/resolve`, `/close` | Support agent |
| GET, POST | `/conversations/{id}/notes` | Viewer / Support agent |

### Public widget (no cookies)
| Method | Path | Notes |
|---|---|---|
| GET | `/public/agents/{public_key}` | name, business name, welcome message only |
| POST | `/public/agents/{public_key}/sessions` | returns a 24-hour visitor token |
| POST | `/public/chat/messages` | `X-Visitor-Token`, `Idempotency-Key` |
| GET | `/public/chat/conversations/{id}/messages` | only the visitor's own conversation |
| POST | `/public/chat/conversations/{id}/handoff` | ask for a human |
| POST | `/public/chat/conversations/{id}/close` | |

### Leads
| Method | Path | Role |
|---|---|---|
| GET | `/leads` | Viewer. filters `temperature`, `status`, `agent_id`, `min_score`, `search` |
| GET | `/leads/{id}` | Viewer |
| PATCH | `/leads/{id}` | Support agent |
| POST | `/leads/{id}/notes` | Support agent |
| GET | `/leads/export` | Admin. streams CSV |
| POST | `/leads/exports` | Admin. background export job |
| GET | `/jobs/{id}`, `/jobs/{id}/download` | Viewer / Admin |

### Analytics
| Method | Path | Role |
|---|---|---|
| GET | `/analytics/overview` | Viewer. `date_from`, `date_to` (max 366 days) |
| GET | `/analytics/conversations` | Viewer. daily series |
| GET | `/analytics/leads` | Viewer. by temperature, status, day |

### Billing
| Method | Path | Role |
|---|---|---|
| GET | `/billing/plans` | public |
| GET | `/billing/subscription` | Admin |
| POST | `/billing/checkout` | Owner. returns a hosted checkout URL |
| POST | `/billing/cancel` | Owner. cancels at period end |
| POST | `/billing/webhooks/{provider}` | provider only; signature verified |
| POST | `/billing/test/complete-checkout` | Owner; exists only when `PAYMENT_PROVIDER=test` |
