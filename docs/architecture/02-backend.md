# 2. Backend

[← Architecture index](README.md)

The backend is one FastAPI application (`backend/app/main.py`, `create_app()`), organised as a modular monolith (see [module shape](01-system-overview.md#module-shape)). The same code runs in the API process and in the Celery worker.

## Application factory

`create_app(settings)` builds everything from configuration, which makes tests swap any dependency:

| `app.state` | Built from | Implementations |
|---|---|---|
| `email` | `CP_EMAIL_BACKEND` | `smtp` (Mailpit locally), `resend`, `console`, `memory` (tests) |
| `rate_limiter` | `CP_REDIS_URL`, env | `RedisRateLimiter`, `MemoryRateLimiter`, `NoopRateLimiter` (tests) |
| `tasks` | `CP_TASK_BACKEND` | `CeleryTaskQueue`, `InlineTaskQueue`, `EagerTaskQueue` |

Settings are a Pydantic `Settings` class (`app/core/config.py`); every variable is prefixed `CP_`. An empty `CP_OPENAI_API_KEY` counts as no key.

Routers are mounted under `CP_API_PREFIX` (`/api/v1`): identity, companies, audit, candidates, jobs, matching, applications, assistant and aitools.

## Request lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant MW as Middleware
    participant D as Dependencies
    participant S as Service
    participant DB as PostgreSQL

    C->>MW: request (cookies, X-CSRF-Token)
    MW->>MW: request id, security headers, no-store on API
    MW->>D: route
    D->>D: get_context: decode access JWT, CSRF check on unsafe methods
    D->>DB: BEGIN → set_config(app.user_id, ...) (after_begin hook)
    D->>DB: load session (not revoked/expired), user, membership or candidate profile
    D->>D: permissions_for(account type, role) → RequestContext
    D->>D: require_company(perm…) / require_candidate
    D->>D: enforce(rate-limit tier)
    D->>S: call service(db, ctx, …)
    S->>DB: queries (RLS applies to every statement)
    S-->>C: Pydantic response, or problem+json on AppError
```

### `RequestContext`

`app/core/context.py` resolves the caller on every authenticated request:

- `user`, `session_id`, `account_type`
- `candidate_id` for candidates; `company_id` and `company_role` for active company members
- `permissions`: the set from `permissions_for(account_type, role)` (`app/core/permissions.py`)

Membership and role are **read from the database on every request**, never from the token. Revoking a role or removing a member takes effect on their next request. The session row is checked too, so logout or refresh-token reuse ends access immediately.

Dependency helpers:

| Helper | Use |
|---|---|
| `CurrentContext` | Any signed-in user |
| `optional_context` | Public endpoints that personalise when signed in (job search, job page) |
| `require_candidate` | Candidate-only endpoints → `403 candidate_only` otherwise |
| `require_company(*perms)` | Active member holding every listed permission → `403 company_only` / `no_company` / `forbidden` |
| `check_csrf` | Double-submit check on every non-safe method, inside `get_context` |

Company endpoints live under `/company/...` and **never take a company id from the URL or body**. The id is the caller's membership, so another tenant's resource id gives 404.

### Tenant context in the database

`app/core/db.py` registers a SQLAlchemy `after_begin` listener. At the start of every transaction it runs:

```sql
SELECT set_config('app.user_id', :user_id, true),
       set_config('app.company_id', :company_id, true),
       set_config('app.candidate_id', :candidate_id, true),
       set_config('app.invite_token_hash', :invite_token_hash, true)
```

`set_rls(session, **values)` updates those values for the open transaction and every later one on the session. Policies read them through `app_user_id()`, `app_company_id()` and `app_candidate_id()` (see [data and tenancy](03-data-and-tenancy.md#row-level-security)). Background tasks receive ids, not contexts, and call `set_rls` themselves before touching data.

## Errors

All errors are RFC 7807 `application/problem+json` with a stable `code`:

```json
{"type": "about:blank", "title": "Not Found", "status": 404, "code": "not_found",
 "detail": "Job not found", "request_id": "…"}
```

`AppError(status, code, detail)` is raised by services. Validation errors become `422 validation_error` with field paths. The frontend shows `detail` through `problemMessage()`.

Conventions: cross-tenant or invisible resources return **404, not 403**, so existence never leaks. State-machine violations return `409`. Rate limits return `429` with `Retry-After`.

## Pagination

List endpoints that can grow use keyset pagination: `Page[T] = {items, next_cursor}`. The cursor is an opaque base64 of the last sort key. Small bounded lists (a job's requirements, a candidate's skills) return plain arrays.

## Rate limiting

`enforce(request, tier, key)` (`app/core/rate_limit.py`) applies Redis sliding windows. `CP_RATE_LIMIT_SCALE` multiplies every limit (E2E runs use 10).

| Tier | Limits | Key | Used by |
|---|---|---|---|
| `auth` | 5/min, 20/hour | IP + email | login, register, reset |
| `api` | 120/min | user | general API |
| `search` | 30/min | user/IP | job and talent search |
| `ai` | 10/min, 100/day | user | every LLM-backed endpoint, `?rerank=true` |
| `upload` | 10/day | user | resume upload |

## Background tasks

`app/core/tasks.py` defines `@task("name")` handlers and a `TaskQueue` protocol with `enqueue(name, **kwargs)`. Handlers take ids (`resume_id`, `user_id`, `candidate_id`, …), open their own session, call `set_rls`, and are idempotent:

| Task | Trigger | Work |
|---|---|---|
| `parse_resume` | Resume upload | Extract text (pypdf / python-docx), parse with the LLM if consented else offline, store the proposal, set status `parsed` or `failed` |
| `embed_candidate` | Profile, skills, experience or preference change | Build PII-free text, skip if the content hash is unchanged, embed (OpenAI with consent, else local), upsert vectors |
| `embed_job` | Job create, update or publish | Same, for jobs, in every embedding space in use (local always, OpenAI when configured) |

**Deviation from the design:** there is no Celery beat. Expiry (pending actions, contact requests, invitations) is checked when the row is read, which needs no scheduler on the free hosting plan.

## Writes the writer can't read back

Some tables are insert-only for the app role: `audit_logs`, `notifications` (for other users), `recommendation_logs` and `ai_runs`. A normal ORM insert adds `RETURNING`, which needs `SELECT` and would fail under RLS, so these inserts use Core `insert(Table).values(...)` without `RETURNING`. Multi-row inserts pass a list to `.values()` so SQLAlchemy doesn't switch to `executemany` with `RETURNING`.

## Email

`app/core/email.py` renders plain-text and HTML templates for verification, password reset and invitations. A failed send is logged and never fails the user's request. Tests use the `memory` backend and read tokens from the outbox.

## Operations CLI

`python -m app.cli <command>`:

| Command | Does |
|---|---|
| `bootstrap-db` | With the owner connection, creates or re-passwords the `careerpilot_app` login role (`NOSUPERUSER NOBYPASSRLS`) |
| `seed-skills` | Upserts the curated skill taxonomy |
| `seed-demo [--reset]` | Creates the demo company, recruiter, jobs, candidates and applications **through the public API**, so seeding exercises the same permission and RLS paths |
| `import-jobs --limit N` | One-time import of real openings from public careers pages (Greenhouse board API); refuses to run again unless `--force` |
| `ai-spend` | Provider spend against the budget |
| `reembed` | Runs the embed tasks for every candidate and job: upgrades fallback vectors once a provider works, and adds missing spaces. Unchanged, up-to-date vectors are skipped |

`start.sh` (container entrypoint) runs `bootstrap-db`, `alembic upgrade head`, `seed-skills`, optionally `seed-demo` (`CP_SEED_DEMO=true`), then uvicorn.
