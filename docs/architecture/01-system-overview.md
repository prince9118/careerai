# 1. System overview

[← Architecture index](README.md)

## Containers

| Container | Technology | Responsibility |
|---|---|---|
| `web` | Next.js 16.4 (App Router), React 19, TypeScript, Tailwind 4, shadcn/ui (Base UI) | Landing page, auth pages, candidate and company portals. Server Components fetch data; `proxy.ts` renews sessions |
| `api` | Python 3.13, FastAPI, SQLAlchemy 2 (async, asyncpg), Pydantic 2 | Every REST endpoint under `/api/v1`, agent chat over SSE, matching, AI orchestration |
| `worker` | Celery (Redis broker), same image as `api` | Resume parsing and embedding refreshes, off the request path |
| `postgres` | PostgreSQL 16 + pgvector | All state, including vectors (HNSW indexes) and resume bytes. RLS enforces tenancy |
| `redis` | Redis 7 | Sliding-window rate limits, Celery broker |
| `mailpit` (local only) | Mailpit | Captures verification, reset and invitation emails. Production uses Resend |
| OpenAI (external) | Chat Completions with JSON-schema outputs, embeddings | Optional; called only through the AI gateway |

The browser talks to one origin. Next.js rewrites `/api/*` to the API, so cookies are first-party and `SameSite=Lax` works without CORS.

## Request paths

| Path | Mode | Notes |
|---|---|---|
| CRUD, search, recommendations, pipeline actions, analytics | Synchronous | Deterministic and latency-sensitive |
| Resume parsing | Background task (`parse_resume`) | 1–30 s. The UI polls the resume status. Upload returns immediately |
| Candidate and job embeddings | Background tasks (`embed_candidate`, `embed_job`) | Triggered on profile or job change, skipped when the content hash is unchanged |
| JD drafting, requirement extraction, preference extraction | Synchronous | Short calls; the UI shows a pending state |
| Match explanations, writing tools, application briefs, interview questions, outreach drafts | Synchronous, on demand | Only when the user clicks; rate-limited per user |
| LLM reranking | Synchronous, opt-in (`?rerank=true`) | One model call over the top 20 |
| Agent chat | Synchronous, streamed over SSE | Tool loop of up to 6 steps per turn |

The background-task layer has three interchangeable backends (`CP_TASK_BACKEND`): `celery` (Compose and production with a worker), `inline` (an asyncio task inside the API process, used on the single-container Render free plan), and `eager` (runs before the request returns, used by tests).

## Repository layout

```
careerai/
├── apps/web/                      Next.js app
│   ├── app/(auth)/                login, register, onboarding, verify, reset, invite
│   ├── app/candidate/             candidate portal (dashboard, profile, resume, jobs, recommendations,
│   │                              applications, assistant, settings)
│   ├── app/company/               company portal (dashboard, jobs, talent, candidates, applications,
│   │                              analytics, assistant, profile, settings)
│   ├── components/                ui/ (shadcn), portal/, jobs/, matching/, applications/, assistant/,
│   │                              ai/, charts/, forms, controls
│   ├── lib/api/                   generated OpenAPI types, browser + server clients
│   ├── proxy.ts                   session renewal and route guard (Next 16 "proxy")
│   └── e2e/                       Playwright journeys
├── backend/
│   ├── app/core/                  config, db + RLS hook, context, security, errors, rate limits,
│   │                              tasks, email, permissions, enums, pagination, ids
│   ├── app/modules/               identity, companies, audit, candidates, skills, jobs, matching,
│   │                              applications, assistant, aitools
│   ├── app/ai/                    LLM gateway, prompts/, schemas, offline implementations, copilot,
│   │                              text extraction, embeddings, tasks
│   ├── app/eval/                  synthetic data generator and evaluation runner
│   ├── app/workers/               Celery app
│   ├── app/seed.py, app/cli.py    demo seed and operational commands
│   ├── alembic/versions/          0001–0008
│   └── tests/                     pytest suites (unit, API, RLS, security matrix, AI)
├── eval/reports/                  latest evaluation report (md + json)
├── docs/                          these documents + reference docs
├── docker-compose.yml             local stack
├── render.yaml                    production blueprint
└── .github/workflows/ci.yml       lint, types, tests, build, E2E
```

## Module shape

Each backend module under `app/modules/<name>/` has the same parts:

| File | Role |
|---|---|
| `router.py` | HTTP only: path, dependencies (context, permission, rate limit), status codes. No business logic |
| `schemas.py` | Pydantic request and response models. These generate the OpenAPI spec and the frontend types |
| `service.py` | Business rules, state machines, authorization beyond the permission map, tenant-scoped queries |
| `models.py` | SQLAlchemy models |

Modules call each other through services, never through routers. **Deviation from the design:** there is no separate `repository.py` layer. Queries live in services, because RLS already enforces scoping and an extra layer added indirection without safety. Talent discovery and analytics live in `matching` and `applications` instead of separate modules.

| Module | Owns |
|---|---|
| `identity` | Users, sessions, refresh-token families, verification and reset tokens, consents |
| `companies` | Companies, members, roles, invitations |
| `audit` | Append-only audit log writer and reader |
| `candidates` | Profile, experiences, educations, skills, preferences, privacy, consents API, blocks, resumes, export and delete |
| `skills` | Skill taxonomy (170 curated skills with aliases and parents), resolve and search |
| `jobs` | Job lifecycle, requirements, public search (hybrid), saved jobs |
| `matching` | Features, embeddings, the engine, reranking, recommendations, talent search, skill gaps |
| `applications` | Applications, stage machine, access grants, contact requests, notes, interviews, notifications, analytics |
| `assistant` | Conversations, messages, memories, pending actions, tool registry, runtime |
| `aitools` | Endpoints for match explanations, writing tools, briefs, interview questions, outreach drafts |
