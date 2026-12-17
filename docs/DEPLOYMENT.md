# Deployment

## Docker services (`docker-compose.yml`)

| Service | Image / build | Role |
|---|---|---|
| `db` | `pgvector/pgvector:pg16` | PostgreSQL with pgvector; `infra/postgres/01-app-role.sh` creates the `app_user` role on first start |
| `redis` | `redis:7-alpine` | rate limits, agent cache, Celery broker and results |
| `mailpit` | `axllent/mailpit` | catches outgoing email in development (http://localhost:8025) |
| `migrate` | `./backend` | runs `alembic upgrade head` once as the database superuser, then exits |
| `backend` | `./backend` | FastAPI on uvicorn, port 8000 (localhost only) |
| `worker` | `./backend` | Celery worker |
| `beat` | `./backend` | Celery beat (hourly analytics, idempotency cleanup) |
| `frontend` | `./frontend` | nginx serving the dashboard and `widget.js`, proxying `/api` to the backend; port 8080 |

Volumes: `pgdata` (database), `storage` (uploaded files and exports), `models` (embedding model cache).

```bash
cp .env.example .env          # then fill in the values below
docker compose up --build
docker compose logs -f backend worker
```

## Environment variables

| Variable | Default | Notes |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` turns on the startup safety checks and hides API docs |
| `FRONTEND_URL` | `http://localhost:8080` | used in email links and checkout redirects |
| `PUBLIC_API_URL` | `http://localhost:8080` | used in the widget snippet (`widget.js` and API base) |
| `CORS_ORIGINS` | `http://localhost:5173` | comma-separated dashboard origins |
| `POSTGRES_USER/PASSWORD/DB` | `postgres/postgres/saas` | superuser, used for migrations |
| `APP_DB_USER/APP_DB_PASSWORD` | `app_user` / — | non-superuser the API uses (RLS applies) |
| `JWT_SECRET_KEY` | — | **required**, 32+ random characters |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 15 | |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 14 | |
| `COOKIE_SECURE` | `false` | must be `true` in production (HTTPS) |
| `GROK_API_KEY` | — | from https://console.x.ai; without it the agent answers with a "not configured" error |
| `GROK_MODEL` | `grok-4.20-non-reasoning` | |
| `GROK_TIMEOUT_SECONDS`, `GROK_MAX_RETRIES` | 30, 3 | |
| `GROK_INPUT_COST_PER_MILLION`, `GROK_OUTPUT_COST_PER_MILLION` | — | optional, for cost estimates |
| `EMBEDDING_PROVIDER` | `local` | or `xai` with `XAI_EMBEDDING_MODEL` |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION` | `BAAI/bge-small-en-v1.5`, 384 | |
| `RAG_TOP_K`, `RAG_MIN_SIMILARITY` | 6, 0.35 | |
| `MAX_UPLOAD_MB` | 10 | nginx allows up to 25 MB |
| `SMTP_HOST/PORT/USER/PASSWORD`, `SMTP_USE_TLS`, `EMAIL_FROM` | Mailpit | |
| `PAYMENT_PROVIDER` | `test` | `stripe` for real payments |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | — | required for Stripe |
| `STRIPE_PRICE_STARTER/PROFESSIONAL/BUSINESS` | — | Stripe price ids for each plan |
| `TEST_WEBHOOK_SECRET` | — | signs test-provider webhooks |
| `ALLOW_TEST_PAYMENTS_IN_PRODUCTION` | `false` | only for public demos |
| `FORWARDED_ALLOW_IPS` | `*` in compose | lets uvicorn read the client IP from nginx |

## Production checklist

1. Put the stack behind HTTPS (a load balancer or a TLS-terminating proxy in front of the `frontend` service).
2. `ENVIRONMENT=production`, `COOKIE_SECURE=true`, a fresh `JWT_SECRET_KEY`, strong database passwords.
3. Set `FRONTEND_URL`, `PUBLIC_API_URL` and `CORS_ORIGINS` to the public https address.
4. Real SMTP credentials.
5. Stripe: create three recurring prices, set the price ids and keys, and point a webhook at
   `https://<host>/api/v1/billing/webhooks/stripe` for `checkout.session.completed`,
   `customer.subscription.updated`, `customer.subscription.deleted` and `invoice.payment_failed`.
6. Back up the `pgdata` and `storage` volumes.
7. Scale `worker` replicas for heavy document uploads; keep exactly one `beat`.

## Embedding the widget

Each agent page shows a snippet like:

```html
<script src="https://app.example.com/widget.js" data-agent-key="pk_…" data-api-url="https://app.example.com" defer></script>
```

Add the website's origin to the agent's "Allowed websites" list to stop other sites from using the key.
