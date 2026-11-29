# Deployment

Production runs on a single Azure VM, deployed automatically from `main` by GitHub Actions.
The [Render Blueprint](#render-blueprint) further down is kept as an alternative.

## Azure VM (production)

Live at **https://careerai.princechaudhary.xyz**.

| | |
|---|---|
| VM | `careerai-vm`, resource group `careerai`, region `uaenorth`, `Standard_D2ps_v6` (2 vCPU, 8 GB, arm64), Ubuntu 24.04, 32 GB disk |
| Network | Static public IP `20.74.247.210`; inbound 22, 80 and 443 only |
| DNS | `careerai.princechaudhary.xyz` A record (Cloudflare, DNS only) |
| App directory | `/opt/careerai` on the VM |

```mermaid
flowchart LR
    U[Browser] -- "443" --> C[caddy<br/>TLS, HTTP to HTTPS]
    C --> W[web :3000]
    W -- "/api/*" --> A[api :8000]
    A --> P[(postgres + pgvector)]
    A --> R[(redis)]
    R --> K[worker<br/>celery]
    K --> P
```

`docker-compose.prod.yml` defines the stack. Only Caddy publishes ports; it obtains and renews
the Let's Encrypt certificate itself. Postgres and Redis are reachable only inside the Compose
network, and their data lives in named volumes (`pgdata`, `redisdata`).

The `api` container runs `start.sh`: it creates the non-owner database role, runs migrations
and seeds the skills taxonomy before serving, so a deploy with a new migration needs no extra
step. The `worker` waits until `api` is healthy.

### Pipeline

```mermaid
flowchart LR
    P[push to main] --> CI[CI<br/>lint, types, tests, E2E]
    CI -- success --> B[Deploy: build<br/>api + web images, arm64]
    B --> G[(GHCR)]
    B --> D[Deploy: roll out<br/>SSH to the VM]
    D --> S[Smoke test<br/>/api/v1/health and /]
```

`.github/workflows/deploy.yml` starts when the `CI` workflow succeeds on a push to `main`:

1. **Build.** Both images are built on an arm64 runner and pushed to GHCR as
   `ghcr.io/prince9118/careerai-api` and `careerai-web`, tagged with the commit SHA and `latest`.
2. **Roll out.** The job copies `docker-compose.prod.yml`, the `Caddyfile`, `deploy.sh` and
   `backup.sh` to `/opt/careerai`, then runs `deploy.sh <sha>` over SSH. The script pulls the
   images, runs `docker compose up -d --wait` and records the tag in `.release`.
3. **Smoke test.** The job requests `/api/v1/health` and `/` over HTTPS and fails if either
   does not answer.

If the new containers do not become healthy, `deploy.sh` puts the previous tag back and the job
fails. Migrations are not reverted, so keep them backward compatible with the previous release.

Deploys never overlap, and a running deploy is not cancelled by a newer push.

**Repository settings the workflow reads** (Settings → Secrets and variables → Actions):

| Name | Kind | Value |
|---|---|---|
| `DEPLOY_SSH_KEY` | secret | Private key of the deploy key authorised for `azureuser` on the VM |
| `DEPLOY_HOST` | variable | VM public IP |
| `DEPLOY_USER` | variable | `azureuser` |
| `DEPLOY_KNOWN_HOSTS` | variable | The VM's SSH host key line, so the job never trusts an unknown host |
| `APP_DOMAIN` | variable | `careerai.princechaudhary.xyz` |

The images are pulled with the job's own short-lived `GITHUB_TOKEN`; no registry password is
stored on the VM.

### Manual deploy and rollback

Actions → **Deploy** → **Run workflow**:

- Leave `image_tag` empty to build and deploy the selected branch.
- Set `image_tag` to an earlier commit SHA to put that release back without rebuilding.

### Settings and secrets

Everything is in `/opt/careerai/.env` on the VM (mode `600`); it is not in the repository or in
GitHub. The database password, the app role password and the JWT secret were generated on the
VM. After editing the file, apply it with:

```bash
cd /opt/careerai && IMAGE_TAG=$(cat .release) docker compose -f docker-compose.prod.yml up -d
```

| Setting | Current value | Notes |
|---|---|---|
| `APP_DOMAIN` | `careerai.princechaudhary.xyz` | Caddy's site address |
| `CP_ENV` | `prod` | Enables the startup checks (strong JWT secret, secure cookies) |
| `CP_TASK_BACKEND` | `celery` | Background work runs in the `worker` container |
| `CP_EMAIL_BACKEND` | `console` | Emails are only written to the `api` log. For real email set `resend`, `CP_RESEND_API_KEY` and `CP_EMAIL_FROM` |
| `CP_OPENAI_API_KEY` | empty | Empty keeps every AI feature offline. After adding a key run `python -m app.cli reembed` in the `api` container |
| `CP_AI_BUDGET_USD` | `10` | Hard monthly cap on OpenAI spend |
| `CP_SEED_DEMO` | `true` | Seeds the demo accounts at start (idempotent) |

### Operations

```bash
ssh azureuser@20.74.247.210
cd /opt/careerai
export IMAGE_TAG=$(cat .release)
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f api worker
docker compose -f docker-compose.prod.yml exec api python -m app.cli ai-spend
# once, to load real openings (refuses to run a second time):
docker compose -f docker-compose.prod.yml exec api python -m app.cli import-jobs --limit 120
```

- **Backups.** Cron runs `backup.sh` daily at 21:15 UTC: a compressed `pg_dump` in
  `/opt/careerai/backups`, kept for 7 days. The dumps are on the VM's own disk, so they do not
  survive losing the VM; copy them elsewhere if the data matters.
- **Restore.** `gunzip -c backups/<file>.sql.gz | docker compose -f docker-compose.prod.yml exec -T postgres psql -U postgres -d careerpilot` into an empty database.
- **Logs.** Docker rotates container logs at 5 × 20 MB per container.
- **Reboots.** Every service has `restart: unless-stopped`, so the stack comes back by itself.

### Other apps on this VM

Caddy in this stack is the VM's only listener on 80 and 443, so it also fronts other apps
hosted here (currently Kith, in `/opt/kith`). Each app:

- joins the Docker network `edge` (created by this stack, subnet `172.30.0.0/24`; Caddy is
  always `172.30.0.2`), and
- writes its own site block to `/opt/caddy-sites/<name>.caddy` on the VM, then reloads Caddy
  with `docker exec careerai-caddy-1 caddy reload --config /etc/caddy/Caddyfile`.

The `Caddyfile` imports every `*.caddy` file in that directory. A broken site block makes the
reload fail and leaves the running configuration in place, but it would stop Caddy from
starting after a restart, so validate a block before leaving it there.

### Rebuilding the VM from scratch

1. Create an arm64 Ubuntu 24.04 VM with Docker and the Compose plugin, open ports 22, 80 and
   443, and point the DNS record at it.
2. Create `/opt/caddy-sites` and `/opt/careerai`, both owned by the deploy user, and write
   `/opt/careerai/.env` (see the table above, plus `POSTGRES_PASSWORD`, `CP_DB_OWNER_URL`, `CP_DB_APP_PASSWORD`, `CP_REDIS_URL`,
   `CP_JWT_SECRET`, `CP_COOKIE_SECURE=true` and `CP_FRONTEND_URL`).
3. Add the deploy public key to the user's `authorized_keys`, update `DEPLOY_HOST` and
   `DEPLOY_KNOWN_HOSTS`, and run the **Deploy** workflow.

## Render Blueprint

`render.yaml` at the repo root is a Render Blueprint that creates four resources:

| Resource | Type | Notes |
|---|---|---|
| `careerpilot-web` | Web service (Docker, `apps/web`) | Next.js standalone server. `API_URL` is baked in at build time |
| `careerpilot-api` | Web service (Docker, `backend`) | `start.sh` creates the DB role, migrates, then serves |
| `careerpilot-db` | Postgres 16 | pgvector is enabled by the first migration. Reachable only over the private network |
| `careerpilot-redis` | Key Value | Rate limiting (later also Celery). Reachable only over the private network |

### First deploy

1. Create a [Resend](https://resend.com) account and an API key.
2. In Render, go to **New → Blueprint**, choose this GitHub repo, and keep the `render.yaml` defaults.
3. When asked, paste the Resend key into `CP_RESEND_API_KEY`.
4. Wait for both services to go live. Check that the subdomains match `careerpilot-web.onrender.com` and `careerpilot-api.onrender.com`. If Render added a suffix, update `API_URL` (web) and `CP_FRONTEND_URL` (api), then redeploy the web service.

### How the database role works

Render hands out one owner connection string (`CP_DB_OWNER_URL`). On every start, `python -m app.cli bootstrap-db` uses it to create (or re-password) a separate login role, `careerpilot_app`, with `NOSUPERUSER NOBYPASSRLS`. The password is `CP_DB_APP_PASSWORD`, which Render generates. The migration grants that role only the table privileges it needs (`audit_logs` and `consents` are insert/select only). The API then connects as that role, so PostgreSQL row-level security applies, exactly as in local development and tests.

If the owner account lacks `CREATEROLE`, the deploy fails with a clear message instead of silently running as the owner. In that case, create a database user in the Render dashboard (Credential Rotation → New credential) and set `CP_DB_APP_LOGIN_ROLE` and `CP_DB_APP_PASSWORD` to its credentials.

### Email

`CP_EMAIL_BACKEND=resend` sends verification, password-reset and invitation emails through the Resend API. Until you verify a domain in Resend, the default sender (`onboarding@resend.dev`) only delivers to your own Resend account address. A failed send is logged and never fails the user's request.

### Free-plan caveats

- Services sleep after 15 minutes idle; the first request afterwards takes about a minute.
- Free Postgres expires 30 days after creation (with a 14-day grace period to upgrade).
- Pre-deploy commands are paid-only, which is why migrations run at container start. Alembic migrations are transactional and idempotent.
- Rate limits key on client IP from `X-Forwarded-For`. Behind Render's proxies plus the Next.js rewrite, the IP chain should be reviewed before relying on per-IP limits in production (tracked for Milestone 11).
