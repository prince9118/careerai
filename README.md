# CareerPilot

**A two-sided AI recruitment platform with explainable matching in both directions.** Candidates get roles that fit what they want next; companies get candidates who fit the role. Every match says why.

One FastAPI backend serves two portals: one for candidates and one for companies. They share a single matching engine, PostgreSQL Row-Level Security for tenant isolation, and an AI layer that drafts, explains and assists but never decides on its own.

| | |
|---|---|
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind 4, shadcn/ui |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2 (async), Pydantic 2, Alembic, Celery |
| Data | PostgreSQL 16 + pgvector (HNSW), Redis |
| AI | OpenAI (`gpt-5-nano`, `text-embedding-3-small`) behind one gateway, with an offline version of every feature |
| Quality | 386 backend tests, 13 Playwright journeys, an evaluation harness, CI on every push |

## Highlights

- **Two-way matching that explains itself.** A deterministic, versioned engine scores six components (semantic, skills, experience, role, location, preferences) with direction-specific weights. A candidate's dealbreakers apply in both directions. Each score lists matched skills, gaps and reasons, and an optional LLM rerank is blended in at 40%.
- **Tenant isolation down to the database.** Company context comes from the caller's membership, never the URL. Services filter by tenant, and **PostgreSQL RLS** hides everything else, because the API connects as a role that cannot bypass it. A generated security matrix tests every company route against the wrong tenant, the wrong role, a candidate and an anonymous visitor.
- **Privacy by design.** Candidates are anonymous to companies until they apply or accept a contact request. Any AI feature that touches a candidate's data runs only with that candidate's consent, and otherwise falls back to its offline version. Prompts never contain contact details.
- **AI that is safe to rely on.**
  - Structured outputs are validated, and empty answers are retried.
  - A faithfulness check rejects any output that names a skill not in its input.
  - Agent tools act as the user, so they can't see more than the user can, and every write waits for the user to confirm.
- **Cost under control.** Cheapest models by default and a **hard $10/month spend cap** enforced inside the gateway. Every request is priced before it is sent. Tests never call OpenAI.

## Architecture

```mermaid
flowchart LR
    B[Browser] --> W[Next.js 16<br/>candidate + company portals]
    W -- "/api/* same-origin" --> A[FastAPI<br/>REST + SSE]
    A --> P[(PostgreSQL + pgvector<br/>RLS on tenant tables)]
    A --> R[(Redis<br/>rate limits · broker)]
    R --> C[Celery worker<br/>resume parsing · embeddings]
    C --> P
    A -. "consent + budget" .-> O[OpenAI]
    C -. "consent + budget" .-> O
```

The full design is in the **[architecture docs](docs/architecture/README.md)**, in ten parts: overview, backend, data and tenancy, security and privacy, AI layer, matching engine, agents, frontend, infrastructure, and tests and evaluation.

## Features

**Candidates**
- Upload a resume (PDF/DOCX). AI parses it into a profile proposal, and nothing changes until you review and import it.
- Profile, skills (taxonomy autocomplete), preferences and dealbreakers, privacy level, consents, company blocks, data export and account deletion.
- Hybrid (semantic + keyword) job search, saved jobs, explained recommendations, skill-gap analysis ("Kubernetes would lift 4 matches") and optional AI re-ranking.
- Per-job writing help: a plain-language match explanation, an application note, a cover letter, and resume-tailoring tips that never invent experience.
- Apply, track progress and upcoming interviews, withdraw, and revoke a company's access.
- A career assistant (streaming chat) that searches, explains and drafts. Anything that changes data needs your confirmation.

**Companies**
- Company profile, team invitations, admin and recruiter roles, and an audit-log viewer.
- Jobs with AI-drafted descriptions, extracted requirements you confirm, and a draft → published → closed → archived lifecycle.
- Talent search over anonymous candidate cards, top matches per job, and contact requests.
- An application pipeline: single and bulk stage moves, rejection reasons, interviews and outcomes, private notes, resumes and candidate notifications.
- AI assist per application: an evidence-based summary, interview questions aimed at claimed skills and gaps, and outreach drafts.
- Hiring analytics: overview, per-job funnel, conversion and time in stage.
- A recruiter assistant for shortlists, summaries and stage moves, all behind confirmation.

## Quick start

Requirements: Docker. For development outside containers you also need [`uv`](https://docs.astral.sh/uv/) and Node 24.

```bash
docker compose up -d --build                       # postgres, redis, mailpit, migrations, api, worker, web
docker compose exec api python -m app.cli seed-demo   # demo company, jobs, candidates, applications
```

| | |
|---|---|
| App | http://localhost:3000 |
| API docs (OpenAPI) | http://localhost:8000/api/v1/docs |
| Email inbox (Mailpit) | http://localhost:8025 |

**Demo accounts** (password `CareerPilot-demo-2026`):

| Role | Email |
|---|---|
| Candidate | candidate@demo.careerpilot.dev |
| Company admin | admin@demo.careerpilot.dev |
| Recruiter | recruiter@demo.careerpilot.dev |

Hot-reload development:

```bash
docker compose up -d postgres redis mailpit
cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload
cd apps/web && npm install && npm run dev
```

## AI features and costs

Every AI feature works without a key, using its deterministic offline version. To use OpenAI, put the key in a `.env` file at the repo root. It is gitignored; never put keys in `.env.example`.

```bash
echo "CP_OPENAI_API_KEY=sk-..." >> .env
docker compose up -d api worker
```

| Setting | Default | Purpose |
|---|---|---|
| `CP_OPENAI_CHAT_MODEL` | `gpt-5-nano` | All text work: parsing, drafting, explanations, reranking, assistants |
| `CP_OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Vectors (1536 dimensions) |
| `CP_AI_BUDGET_USD` | `10` | Hard spend cap per calendar month. `0` keeps everything offline |
| `CP_AI_BUDGET_PERIOD` | `month` | Or `total` for a one-off cap |

- Every request is priced at its worst case **before** it is sent and refused if it could cross the cap. Actual cost is charged afterwards.
- `docker compose exec api python -m app.cli ai-spend` shows spend so far.
- After adding a key, run `python -m app.cli reembed` to upgrade existing vectors.
- Every call is logged in `ai_runs`, with tokens, cost and status.

## Quality

```bash
cd backend && uv run pytest                     # 386 tests against real Postgres + RLS (no OpenAI calls)
cd backend && uv run ruff check . && uv run mypy app
cd apps/web && npm run lint && npm run typecheck && npm run build
cd apps/web && npm run e2e                      # 13 Playwright journeys against the running stack
cd backend && uv run python -m app.eval.run     # evaluation report (offline; add --provider openai for the LLM paths)
```

Latest offline evaluation results ([full report](eval/reports/latest.md)):

| Measure | Result |
|---|---|
| Resume parsing: skills F1 · experience recall | 0.97 · 1.0 |
| Job-description extraction: skills precision · recall | 0.83 · 1.0 |
| Ranking, company → candidate (NDCG@10) | **0.96** for the engine vs 0.92 for the best baseline |
| Ranking, candidate → job (NDCG@10) | 0.91 for the engine vs 0.96 for keyword overlap: the open tuning target |
| Explanation faithfulness | 100% of 1,800 explanations name only real skills |

CI runs lint, types, tests, a migration-drift check, the frontend build and the E2E suite on every push. When it passes on `main`, the Deploy workflow builds the images and rolls them out to production.

## Project structure

```
apps/web/        Next.js app: (auth), candidate/, company/ portals; components; typed API client; e2e/
backend/app/     core/ (config, db + RLS, auth, rate limits, tasks) · modules/ (identity, companies,
                 candidates, skills, jobs, matching, applications, assistant, aitools, audit) ·
                 ai/ (gateway, prompts, budget, offline versions) · eval/
backend/alembic/ migrations 0001–0010, including RLS policies and SECURITY DEFINER functions
docs/            architecture/ plus data model, permissions, API contracts, deployment
eval/reports/    latest evaluation report
```

## Status and next steps

All planned features are built and tested. Still to do:

- **Production deploy** on an Azure VM at https://careerai.princechaudhary.xyz, shipped from `main` by GitHub Actions (see [deployment](docs/deployment.md)). A Render blueprint is kept in [`render.yaml`](render.yaml).
- **Mobile navigation** for the portals (the top menu is hidden on narrow screens).
- A **live-model evaluation** run, and tuning candidate → job ranking.
- A pre-launch security review of rate limiting behind the hosting proxy.

## Documentation

- [Architecture](docs/architecture/README.md)
- [Data model and ER diagram](docs/data-model.md)
- [Permissions, tenancy and privacy](docs/permissions.md)
- [API contracts](docs/api-contracts.md)
- [Deployment](docs/deployment.md)
- [Milestones and decisions](docs/README.md)
