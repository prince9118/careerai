# CareerPilot — System Architecture

Status: **Draft for approval** (Milestone 1). No implementation exists yet.

Related: [Data model](data-model.md) · [Permissions & privacy](permissions.md) · [API contracts](api-contracts.md) · [Decisions & open questions](README.md)

---

## 1. Overview

CareerPilot is a two-sided recruitment marketplace. Both sides share one backend, one identity system and one matching engine:

- **Candidates** build a profile (mostly from an AI-parsed resume), state their preferences, get ranked job recommendations with explanations, and apply.
- **Companies** post jobs (AI-assisted), find and rank candidates for each job, and run applications through a hiring pipeline.

The backend is a **modular monolith**: one FastAPI codebase split into domain modules with strict internal boundaries, plus Celery workers that run the same code for background AI work. For this scope that is the right trade-off. One deployable and one database keep transactions, tenancy enforcement and testing simple. The module boundaries still allow a service to be split out later if one needs to scale on its own (for example, embeddings).

```mermaid
flowchart LR
    subgraph Client
        B[Browser]
    end

    subgraph Web["Next.js app (App Router)"]
        L[Landing / auth / onboarding]
        CP[Candidate portal]
        CO[Company portal]
    end

    subgraph Backend
        API[FastAPI API<br/>/api/v1]
        W[Celery workers<br/>queues: ai, embeddings, default]
        BEAT[Celery beat<br/>scheduled jobs]
    end

    PG[(PostgreSQL 16<br/>+ pgvector)]
    R[(Redis<br/>broker · cache · rate limits)]
    S3[(Object storage<br/>S3-compatible: resumes)]
    OAI[OpenAI API<br/>chat · structured outputs · embeddings]

    B --> Web
    Web -- "/api/* rewrite (same origin)" --> API
    API --> PG
    API --> R
    API --> S3
    API -- "agent chat (streaming)" --> OAI
    API -- enqueue --> R
    R --> W
    BEAT --> R
    W --> PG
    W --> S3
    W --> OAI
```

### Request paths

| Path | Sync or async | Why |
|---|---|---|
| CRUD, search, recommendations, pipeline actions | Sync (API) | Latency-sensitive, deterministic |
| Agent chat | Sync, streamed over SSE | User is waiting; tokens stream |
| Resume parsing, JD requirement extraction | Async (Celery `ai` queue), UI polls status | 5–30 s LLM calls; must not hold HTTP workers |
| Embedding generation, re-embedding on profile/job change | Async (Celery `embeddings` queue) | Batched, retryable, debounced |
| LLM match explanation summaries | Async, cached | Optional enrichment; deterministic explanation is always available immediately |
| Nightly recommendation precompute, expiry cleanup | Celery beat | Background |

---

## 2. Repository layout

```
careerpilot/
├── apps/web/                    # Next.js 15 App Router, TS, Tailwind, shadcn/ui
│   ├── app/
│   │   ├── (marketing)/         # public landing page
│   │   ├── (auth)/login, register, onboarding
│   │   ├── candidate/...        # candidate portal routes
│   │   └── company/...          # company portal routes
│   ├── components/ (ui/ = shadcn, shared/, candidate/, company/)
│   ├── lib/api/                 # typed client generated from OpenAPI
│   └── proxy.ts                 # Next 16 "proxy" (ex-middleware): session renewal + route guard
├── backend/
│   ├── app/
│   │   ├── core/                # config, db sessions, security, tenancy, rate limit, errors
│   │   ├── modules/
│   │   │   ├── identity/        # users, sessions, auth
│   │   │   ├── companies/       # companies, members, invitations
│   │   │   ├── candidates/      # profile, experience, skills, preferences, privacy, resumes
│   │   │   ├── jobs/            # job lifecycle, requirements
│   │   │   ├── applications/    # applications, stages, notes, interviews
│   │   │   ├── talent/          # candidate discovery, access grants, contact requests
│   │   │   ├── matching/        # retrieval, scoring, ranking, explanations
│   │   │   ├── assistant/       # agent runtime, tools, conversations, memory
│   │   │   ├── analytics/       # funnel metrics
│   │   │   └── audit/           # audit log writer + reader
│   │   ├── ai/                  # LLM gateway, prompts/, parsers, extractors, embeddings
│   │   └── workers/             # Celery app + task entry points
│   ├── alembic/
│   └── tests/ (unit/, integration/, security/)
├── eval/                        # datasets, gold labels, runners, reports/
├── infra/                       # Dockerfiles, docker-compose.yml, deploy configs
└── docs/
```

Each backend module has the same internal shape: `router.py` (HTTP), `schemas.py` (Pydantic I/O), `service.py` (business rules, authorization), `repository.py` (SQLAlchemy queries, always tenant-scoped), `models.py`. Routers never touch the ORM directly. Modules call each other only through services.

---

## 3. Backend components

### 3.1 Core

- **FastAPI + Pydantic v2** for HTTP and validation. Every request and response body is a Pydantic model, so the OpenAPI spec is complete and the frontend client is generated from it.
- **SQLAlchemy 2.0 async (asyncpg)** in the API. **Sync SQLAlchemy (psycopg 3)** in Celery workers, which don't work well with asyncio. Both share the same model definitions.
- **Alembic** for all schema changes, including the pgvector extension, enums, HNSW indexes and RLS policies.
- **Errors** follow RFC 7807 `application/problem+json`, with a stable `code` field.
- **Observability**: structured JSON logs with a `request_id`, plus an `ai_runs` table that records every LLM call (model, prompt version, tokens, latency, cost, status).

### 3.2 Identity and tenancy

- Our own auth inside FastAPI, with no third-party IdP. Passwords are hashed with Argon2id. A 15-minute **access JWT** holds identity only (`sub`, `sid`). An opaque **refresh token** lasts 30 days, is stored hashed in `sessions`, and rotates on every use. Reusing an old refresh token revokes the whole token family.
- Both tokens are sent as `HttpOnly; Secure; SameSite=Lax` cookies with path `/`. Next.js rewrites `/api/*` to FastAPI, so the browser only ever talks to one origin. Mutating requests also require a double-submit CSRF header.
- **Roles and membership are resolved from the database on every request.** They are never read from the JWT, so a removed recruiter loses access immediately and not 15 minutes later.
- A `RequestContext` dependency builds `{user, account_type, candidate_id?, company_id?, company_role?}`. Company endpoints live under `/company/...` and take the company from the caller's membership, never from the URL or request body. That rules out cross-tenant ID-substitution (IDOR) by design.
- **Defence in depth**: PostgreSQL Row-Level Security on company-owned tables. At the start of each transaction the API runs `SET LOCAL app.company_id` and `SET LOCAL app.user_id`. A query that forgets its tenant filter returns nothing instead of leaking data. See [permissions.md §5](permissions.md#5-tenant-isolation).

### 3.3 AI layer (`app/ai/`)

Every call to OpenAI goes through one **LLM gateway**. It handles:

- **Structured outputs**: Pydantic model → strict JSON schema → validated response. If validation fails, it retries once with the validation error, then fails visibly. It never accepts unvalidated output.
- Timeouts, exponential backoff, and a per-user daily token budget enforced in Redis.
- A **versioned prompt registry**: prompts are files in `ai/prompts/`, each with a version id that is recorded in `ai_runs`. That record lets the eval framework attribute a metric change to a specific prompt version.
- **Untrusted-input handling**: resume and JD text go inside delimited data blocks, never into instructions, and are length-capped. Matching scores come from deterministic features, not from LLM judgement, so a hidden "rank me first" line in a resume cannot change a score.
- A `FakeLLM` implementation, so tests and CI run without network calls.

Model names are configuration, never hardcoded: `OPENAI_CHAT_MODEL`, `OPENAI_FAST_MODEL`, `OPENAI_EMBEDDING_MODEL`. The default embedding model is `text-embedding-3-small` (1536 dimensions). The current OpenAI model lineup will be checked when the AI milestone starts.

| # | Service | Input → Output | Runs |
|---|---|---|---|
| 1 | **Resume parser** | PDF/DOCX → text (pypdf / python-docx) → `ParsedResume` (contact, experiences, education, skills with years, summary) | Celery `ai` |
| 2 | **JD extractor** | Job description → `JobRequirements` (required/preferred skills, years, seniority, work mode, location, salary) | Celery `ai` |
| 2b | **JD generator** | Title + short brief + company profile → Markdown JD draft | Sync, streamed |
| 3 | **Preference extractor** | Free text or chat turn → `PreferencePatch` (titles, work modes, locations, salary, exclusions, dealbreakers) | Sync, small model |
| 4 | **Career agent** | Chat with tools (§3.5) | Sync, SSE |
| 5 | **Recruiter agent** | Chat with tools (§3.5) | Sync, SSE |
| 6 | **Embedding service** | Builds a canonical text per entity, hashes it, embeds only on hash change, upserts the vector | Celery `embeddings` |
| 7 | **Semantic retrieval** | Query text or entity vector + SQL filters → top-K ids via pgvector HNSW | Sync |
| 8 | **Matching engine** | (candidate, job, direction) → score + component breakdown + explanation | Sync |
| 9 | **Ranking & recommendation** | Retrieval → gates → scoring → diversity → logging | Sync, cached in Redis |
| 10 | **Eval framework** | Datasets + gold labels → metrics report | CLI / CI |

**AI output never overwrites user data silently.** Parsed resume fields and extracted JD requirements are stored as a *proposal*. The user reviews them in the UI and confirms, and only then are they merged into the profile or job. Fields the user edited by hand are never overwritten by a re-parse.

**Skill normalisation.** Raw skill strings are mapped to a canonical `skills` taxonomy in three steps: exact alias match, then embedding nearest neighbour at cosine ≥ 0.85, then a new unverified skill if nothing matches. The taxonomy is seeded with roughly 1,500 curated tech and business skills, drawn from the openly licensed ESCO/O*NET sources. Normalisation is what makes "Postgres" match "PostgreSQL" and lets skill coverage be computed exactly.

**PII kept out of embeddings.** The text that gets embedded contains no name, email, phone, links or employer names. It contains only headline, summary, titles, skills and experience descriptions.

### 3.4 Two-way matching engine

Both directions use **one scoring framework** with direction-specific weights and gates.

```mermaid
flowchart LR
    Q[Subject<br/>candidate or job] --> RET[1 · Retrieve<br/>pgvector ANN top-200<br/>+ SQL prefilters]
    RET --> GATE[2 · Hard gates<br/>direction-specific]
    GATE --> FEAT[3 · Feature scoring<br/>6 components, each 0..1]
    FEAT --> AGG[4 · Weighted sum<br/>direction weights]
    AGG --> DIV[5 · Diversity / dedupe]
    DIV --> EXP[6 · Explanation<br/>deterministic + optional LLM summary]
    EXP --> LOG[(recommendation_logs)]
```

**Score**

```
score(c, j, d) = gate_d(c, j) × Σ_k  w_{d,k} · f_k(c, j)       f_k ∈ [0,1], Σ_k w_{d,k} = 1
```

| Component `f_k` | Definition (summary) |
|---|---|
| `semantic` | Cosine(candidate profile vector, job vector), rescaled from a calibrated range [τ_lo, τ_hi] to [0,1] |
| `skills` | Weighted coverage: (Σ required matches + 0.5 · Σ preferred matches) / (n_req + 0.5 · n_pref). A related-skill match (taxonomy parent or skill-vector similarity ≥ 0.8) earns half credit. A skill with years below the job's `min_years` earns partial credit |
| `experience` | 1.0 if within [min, max]. Linear decay below min. Mild decay above max + 3 years (floor 0.7) |
| `role` | Similarity between the job title and the candidate's desired and recent titles (title vectors), minus a penalty for seniority-level distance |
| `location` | Remote job + candidate accepts remote → 1. Same metro → 1. Willing to relocate → 0.6. Otherwise 0 |
| `preferences` | Mean of salary-range overlap, employment-type fit, and industry and company-size fit. Unknowns score a neutral 0.5 |

**Direction-specific rules (initial weights; tuned by the eval in Milestone 10)**

| | Candidate → Job | Company → Candidate |
|---|---|---|
| `semantic` | 0.20 | 0.15 |
| `skills` | 0.25 | 0.35 |
| `experience` | 0.10 | 0.20 |
| `role` | 0.15 | 0.15 |
| `location` | 0.15 | 0.05 |
| `preferences` | 0.15 | 0.10 |
| **Hard gates** | Job is published · company not blocked by candidate · job not dismissed · **candidate dealbreakers** (e.g. remote-only, minimum salary when the job discloses a salary, excluded industries) | Candidate is **eligible** (discoverable and not `not_looking`, *or* has applied, *or* granted access) · company not blocked · **candidate dealbreakers also apply**: a candidate is never recommended for a job they have said they don't want |
| Must-have skills | Not a gate. Shown as missing skills, so candidates can see stretch roles | Not a gate, but weighted heavily and flagged, so recruiters can see near misses |

Candidate dealbreakers are enforced in both directions. That is how the company side respects the candidate's explicit preferences.

**Explanation object.** Built deterministically from the component scores, so every claim is traceable to data:

```json
{
  "score": 0.82, "band": "strong",
  "components": {
    "skills": {"score": 0.86, "matched": ["Python", "FastAPI", "PostgreSQL"],
               "partial": [{"skill": "Kubernetes", "via": "Docker"}],
               "missing_required": ["Terraform"], "missing_preferred": ["Go"]},
    "experience": {"score": 1.0, "candidate_years": 6, "required": "4-8"},
    "location": {"score": 1.0, "reason": "Remote role; candidate accepts remote"}
  },
  "highlights": ["Matches 5 of 6 required skills", "6 years vs 4–8 required"],
  "gaps": ["Terraform (required)", "Go (preferred)"],
  "summary": null
}
```

`summary` is an optional one- or two-sentence LLM paraphrase generated *from this object only*. The eval checks it for faithfulness: every skill it names must appear in `matched` or `gaps`.

**Skill-gap analysis.** For a candidate, the service collects the missing required and preferred skills across their top-N recommended jobs (or one target job, or a target role). It ranks each missing skill by frequency × importance × score uplift, and lists which jobs that skill would make "strong" matches.

**Versioning.** Weights, thresholds and τ values live in a versioned `RankingConfig`. Every served recommendation is logged with `ranking_version`, so offline evaluation and later A/B comparison are possible.

**Caching.** Candidate recommendations are cached in Redis for 15 minutes and invalidated when the profile, preferences or embedding changes. Precomputed nightly by Celery beat for dashboard speed.

### 3.5 Agent runtime

Both agents run on one runtime. Each agent has a different system prompt and tool set.

```mermaid
sequenceDiagram
    participant U as User (UI)
    participant API as Agent runtime
    participant LLM as OpenAI
    participant T as Tool (service layer)
    U->>API: POST message (SSE)
    API->>LLM: history + memory + tools
    LLM-->>API: tool_call(search_jobs, args)
    API->>API: validate args (Pydantic) + authorize(ctx)
    API->>T: execute as the user
    T-->>API: redacted DTO
    API->>LLM: tool result
    LLM-->>API: tool_call(apply_to_job, args)  [write tool]
    API->>API: create pending_action (no side effect)
    API-->>U: event: action.proposed {preview}
    U->>API: POST /assistant/actions/{id}/confirm
    API->>T: execute with the user's normal authorization
```

Rules:

1. **Tools are typed.** Each tool declares a Pydantic input model, the permission it requires, and a side-effect class: `read` or `write`. Invalid arguments are returned to the model as a tool error. They are never executed.
2. **The agent acts as the user, never above them.** A tool calls the same service-layer function the REST endpoint uses, so it goes through the same authorization and redaction. The recruiter agent cannot see candidate data that the recruiter can't see.
3. **Write tools never execute directly.** They create a `pending_action` with a human-readable preview that expires after 10 minutes. The user confirms it through a normal authenticated endpoint. The confirmed action is audited with `actor_type=agent`.
4. Each turn is limited to 6 tool iterations, and token budgets apply.
5. **Memory** works at three levels:
   - Short-term: the recent messages in the conversation.
   - Rolling summary: a summary of older turns, stored on the conversation.
   - Long-term: facts in `agent_memories` (for example "prefers fintech, avoiding agencies"). These are extracted by the agent's `remember` tool. The user can see and delete them.

| Career agent tools | Class | Recruiter agent tools | Class |
|---|---|---|---|
| `get_my_profile` | read | `list_my_jobs` | read |
| `search_jobs(query, filters)` | read | `get_job(job_id)` | read |
| `get_recommendations` | read | `search_candidates(job_id?, query, filters)` | read |
| `explain_match(job_id)` | read | `rank_candidates_for_job(job_id)` | read |
| `skill_gap(target)` | read | `get_candidate(candidate_id)` (redacted per access) | read |
| `list_my_applications` | read | `compare_candidates(ids, job_id)` | read |
| `remember(fact)` | write (own memory, no confirmation) | `pipeline_stats(job_id?)` | read |
| `update_preferences(patch)` | **write · confirm** | `draft_outreach(candidate_id, job_id)` | read (draft text only) |
| `save_job(job_id)` | **write · confirm** | `send_contact_request(...)` | **write · confirm** |
| `apply_to_job(job_id, resume_id)` | **write · confirm** | `move_application_stage(app_id, stage)` | **write · confirm** |
| | | `generate_job_description(brief)` | read (draft) |

### 3.6 Background work (Celery)

| Queue | Tasks |
|---|---|
| `ai` | `parse_resume`, `extract_job_requirements`, `summarize_match_explanation`, `summarize_conversation` |
| `embeddings` | `embed_candidate`, `embed_job`, `embed_skill_batch`. Debounced 30 s per entity with a Redis lock; skipped if `content_hash` is unchanged |
| `default` | notifications, email (Mailpit locally) |
| beat | nightly recommendation precompute · expire `pending_actions` · expire invitations and contact requests |

Tasks are idempotent: they are keyed by entity id and content hash. They retry with backoff, and the failure state is visible in the UI (for example, resume status `failed` with a "retry" button).

---

## 4. Frontend architecture

- **One Next.js app** serves the landing page, both portals and the auth pages. `proxy.ts` (called middleware before Next.js 16) renews expired access tokens and sends anonymous visitors to login. A server-side `PortalGate` redirects by account type. Candidates cannot load `/company/*` and recruiters cannot load `/candidate/*`. The API remains the real security boundary; the middleware only routes users.
- **Server Components** fetch page data on the server, forwarding the cookie. **Client Components** handle interactivity, with TanStack Query for mutations and polling (for example, resume parse status).
- **Typed API client**: `openapi-typescript` generates types from FastAPI's OpenAPI spec, so a contract change becomes a frontend compile error.
- Forms use react-hook-form + zod. The UI uses shadcn/ui on Tailwind. Agent chat renders SSE events with confirmation cards for `action.proposed`.
- Route map:

| Candidate | Company | Shared |
|---|---|---|
| `/candidate/dashboard` | `/company/dashboard` | `/` (landing) |
| `/candidate/profile` | `/company/profile` | `/login` |
| `/candidate/resume` | `/company/jobs`, `/company/jobs/new`, `/company/jobs/[id]` | `/register` |
| `/candidate/jobs`, `/candidate/jobs/[id]` | `/company/talent` | `/onboarding` |
| `/candidate/recommendations` | `/company/candidates/[id]` | `/invite/[token]` |
| `/candidate/assistant` | `/company/applications` | |
| `/candidate/applications` | `/company/analytics` | |
| `/candidate/settings` (privacy, consents, blocks, data export, delete) | `/company/settings` (members, invitations, audit log, assistant) | |

The recruiter agent appears as a side panel across company pages. A full page for it is optional.

---

## 5. Security summary

Full detail is in [permissions.md](permissions.md).

- **Authentication**: Argon2id hashing, rotating refresh tokens with reuse detection, HttpOnly cookies, CSRF protection, and per-account login lockout and backoff.
- **Authorization** has three layers:
  1. A role → permission map.
  2. Resource checks in services: tenant ownership and candidate access grants.
  3. PostgreSQL RLS.
- **Privacy**: tiered candidate visibility (anonymised search cards → full profile only after the candidate applies or accepts a contact request), company blocking, consent records, data export, and account deletion.
- **Resumes**: private bucket and random object keys. The API issues 60-second pre-signed URLs only after an authorization check, and every company-side view or download is audited. Uploads are limited to PDF/DOCX, ≤ 5 MB, with MIME type checked from the file content.
- **Rate limiting** (Redis sliding window) by tier: auth endpoints, general API, AI endpoints, and per-user daily LLM token budget.
- **Audit log**: append-only (the app's database role has no UPDATE/DELETE on it). It covers every recruiter access to candidate data and every pipeline and membership change.
- **IDs**: UUIDs everywhere. No sequential ids are exposed.

---

## 6. Infrastructure and deployment

**Local (Docker Compose):** `web`, `api`, `worker`, `beat`, `postgres` (pgvector/pgvector:pg16), `redis`, `minio` (S3), `mailpit`. Running `make dev` starts the stack, `make seed` loads the demo data, and `make test` runs all suites.

**Production (proposed, needs your choice; see [README](README.md)):**

| Component | Proposed host | Why |
|---|---|---|
| Web (Next.js) | Vercel | Native Next.js hosting, preview deploys |
| API + worker + beat | Render (or Fly.io / Railway), from the same Docker image | Long-running Celery workers need a container host |
| PostgreSQL + pgvector | Neon or Supabase (Postgres only) | Managed, supports pgvector |
| Redis | Upstash or Render Key Value | Managed |
| Object storage | Cloudflare R2 (S3 API) | Cheap, S3-compatible |

**CI (GitHub Actions):** lint (ruff, eslint), type-check (mypy, tsc), backend tests against a Postgres + pgvector service container, frontend unit tests, Playwright E2E against the Compose stack, and an offline eval smoke test using recorded fixtures. Deploys run from `main`. Alembic migrations run as a release step.

---

## 7. Testing strategy

| Layer | Tooling | Focus |
|---|---|---|
| Unit | pytest | Scoring functions, gates, state machine, permission map, skill normalisation, prompt-output validation |
| Integration | pytest + httpx AsyncClient + real Postgres/pgvector | Every endpoint: happy path, validation, authorization |
| **Security suite** | pytest | Generated matrix: every company-scoped endpoint × (other tenant, wrong role, candidate, anonymous) must return 404/403. Redaction tests on candidate views. RLS tests with the app filter removed |
| AI | FakeLLM + recorded fixtures | Deterministic pipeline tests. Live-model tests are marked and run manually or in the eval |
| Frontend | Vitest + Testing Library | Components, forms |
| E2E | Playwright | Candidate onboarding → resume → recommendations → apply. Recruiter: job post → talent search → shortlist → interview → hire. Agent confirmation flow |
| Eval | `eval/` runner | See Milestone 10 |

Cross-tenant access returns **404, not 403**, so a company cannot learn that another company's resource exists.
