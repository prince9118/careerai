# Deployment (Render)

`render.yaml` at the repo root is a Render Blueprint that creates four resources:

| Resource | Type | Notes |
|---|---|---|
| `careerpilot-web` | Web service (Docker, `apps/web`) | Next.js standalone server. `API_URL` is baked in at build time |
| `careerpilot-api` | Web service (Docker, `backend`) | `start.sh` creates the DB role, migrates, then serves |
| `careerpilot-db` | Postgres 16 | pgvector is enabled by the first migration. Reachable only over the private network |
| `careerpilot-redis` | Key Value | Rate limiting (later also Celery). Reachable only over the private network |

## First deploy

1. Create a [Resend](https://resend.com) account and an API key.
2. In Render, go to **New → Blueprint**, choose this GitHub repo, and keep the `render.yaml` defaults.
3. When asked, paste the Resend key into `CP_RESEND_API_KEY`.
4. Wait for both services to go live. Check that the subdomains match `careerpilot-web.onrender.com` and `careerpilot-api.onrender.com`. If Render added a suffix, update `API_URL` (web) and `CP_FRONTEND_URL` (api), then redeploy the web service.

## How the database role works

Render hands out one owner connection string (`CP_DB_OWNER_URL`). On every start, `python -m app.cli bootstrap-db` uses it to create (or re-password) a separate login role, `careerpilot_app`, with `NOSUPERUSER NOBYPASSRLS`. The password is `CP_DB_APP_PASSWORD`, which Render generates. The migration grants that role only the table privileges it needs (`audit_logs` and `consents` are insert/select only). The API then connects as that role, so PostgreSQL row-level security applies, exactly as in local development and tests.

If the owner account lacks `CREATEROLE`, the deploy fails with a clear message instead of silently running as the owner. In that case, create a database user in the Render dashboard (Credential Rotation → New credential) and set `CP_DB_APP_LOGIN_ROLE` and `CP_DB_APP_PASSWORD` to its credentials.

## Email

`CP_EMAIL_BACKEND=resend` sends verification, password-reset and invitation emails through the Resend API. Until you verify a domain in Resend, the default sender (`onboarding@resend.dev`) only delivers to your own Resend account address. A failed send is logged and never fails the user's request.

## Free-plan caveats

- Services sleep after 15 minutes idle; the first request afterwards takes about a minute.
- Free Postgres expires 30 days after creation (with a 14-day grace period to upgrade).
- Pre-deploy commands are paid-only, which is why migrations run at container start. Alembic migrations are transactional and idempotent.
- Rate limits key on client IP from `X-Forwarded-For`. Behind Render's proxies plus the Next.js rewrite, the IP chain should be reviewed before relying on per-IP limits in production (tracked for Milestone 11).
