# CareerPilot

A two-sided AI recruitment platform. Candidates find relevant roles and companies find qualified candidates through one shared, explainable two-way matching engine.

**Status:** Milestones 1–10 are complete; Milestone 11 (production deploy and polish) is in progress. See the [milestone plan](docs/README.md#milestone-plan).

| | |
|---|---|
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind 4, shadcn/ui |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2 (async), Pydantic 2, Alembic |
| Data | PostgreSQL 16 + pgvector, Redis |
| AI | OpenAI API (structured outputs, embeddings), Celery workers; offline fallbacks when no key is set |

## What works today

**Platform**
- Register, log in, log out, email verification and password reset (Mailpit locally, Resend or SMTP in production).
- Sessions: a 15-minute access JWT and a rotating refresh token in HttpOnly cookies, with reuse detection that revokes the whole session family. Double-submit CSRF, Argon2id, Redis rate limiting.
- Roles: candidate, company recruiter, company admin, from one role-to-permission map re-read on every request.
- **Tenant isolation in three layers:** company context comes from the caller's membership (never the URL), repositories filter by tenant, and **PostgreSQL Row-Level Security** blocks the rest. Cross-tenant requests return 404.
- Append-only audit log; in-app notifications.

**Candidate portal**
- Profile, experience, education, skills (taxonomy autocomplete), preferences and dealbreakers, privacy tiers, consents, company blocks, data export and account deletion.
- Resume upload (PDF/DOCX, content-sniffed). It is parsed by the LLM with consent, otherwise by a local parser, and the candidate reviews suggested changes before import.
- Hybrid (semantic + keyword) job search, saved jobs, explained recommendations ("For you") and skill-gap analysis.
- Apply with a note; track applications with a simple progress view, upcoming interviews and withdrawal. Manage which companies can see the full profile.
- AI writing help per job: plain-language match explanations, a cover-letter draft, an application-note draft, and resume-tailoring suggestions that never invent skills.
- Optional AI re-ranking of recommendations.
- Career assistant: a streaming chat agent that searches jobs, explains matches and drafts applications. Every write needs a confirmation card.

**Company portal**
- Company profile, team invitations and roles, audit-log UI.
- Jobs: create, AI-drafted descriptions, requirement extraction, a requirements editor, and a publish/pause/close lifecycle.
- Talent search with anonymised candidate cards, top matches per job, and contact requests that unlock the full profile when the candidate accepts.
- Applications pipeline: stage transitions (single and bulk), rejection reasons, interviews with outcomes, private notes, resume access, and candidate notifications.
- Hiring analytics: overview, per-job funnel and stage conversion.
- AI assist on each application: an evidence-based summary and interview questions aimed at claimed skills and gaps. AI outreach drafts for contact requests, plain-language match explanations, and optional AI re-ranking of top matches.
- Recruiter assistant: shortlists candidates, summarises applications and moves stages, all behind confirmation.

**Quality**
- An evaluation harness for resume parsing, JD extraction, ranking (NDCG@10 / MRR / P@5 against baselines) and explanation faithfulness. See the [latest report](eval/reports/latest.md).

## Turning on the LLM features

Every AI feature has a deterministic offline version, so the app works without a key. To use OpenAI, put the key in a `.env` file at the repo root (gitignored) and restart:

```bash
echo "CP_OPENAI_API_KEY=sk-..." >> .env
docker compose up -d api worker
```

AI features use a candidate's data only if that candidate allowed AI processing in Settings (the demo candidate has). Costs are kept to a minimum:

- **Cheapest models:** `gpt-5-nano` with minimal reasoning for all text work, and `text-embedding-3-small` for vectors. Override them with `CP_OPENAI_CHAT_MODEL` and `CP_OPENAI_EMBEDDING_MODEL`.
- **Hard cap:** `CP_AI_BUDGET_USD` (default **$10 per calendar month**). Every request is priced before it is sent; one that could cross the cap is refused, and the feature falls back to its offline version. `python -m app.cli ai-spend` shows spend so far.
- **Free testing:** backend tests and CI use a fake model and never call OpenAI. To run the E2E suite locally for free, start the stack without the key: `CP_OPENAI_API_KEY= docker compose up -d api worker`. `--provider openai` evals use small samples by default and print what they cost. Every call is logged in `ai_runs`, with tokens and cost.

## Demo accounts

`uv run python -m app.cli seed-demo --reset` (or `CP_SEED_DEMO=true` at container start) creates a demo company with jobs, candidates and applications. Password for all: `CareerPilot-demo-2026`.

| Role | Email |
|---|---|
| Candidate | candidate@demo.careerpilot.dev |
| Company admin | admin@demo.careerpilot.dev |
| Recruiter | recruiter@demo.careerpilot.dev |

## Run it locally

Requirements: Docker, plus `uv` and Node 24 for development outside containers.

```bash
docker compose up -d --build          # postgres, redis, mailpit, migrations, api, web
```

- App: http://localhost:3000
- API docs (OpenAPI): http://localhost:8000/api/v1/docs
- Email inbox (Mailpit): http://localhost:8025

Development with hot reload:

```bash
docker compose up -d postgres redis mailpit
cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload
cd apps/web && npm install && npm run dev
```

## Tests

```bash
cd backend && uv run pytest           # 386 tests: auth, RLS, authorization matrix, profiles, jobs, AI, matching, applications, agents
cd backend && uv run ruff check . && uv run mypy app
cd apps/web && npm run lint && npm run typecheck && npm run build
cd apps/web && npm run e2e            # Playwright against the running stack (13 end-to-end tests)
cd backend && uv run python -m app.eval.run   # writes eval/reports/latest.md
```

`tests/test_security_matrix.py` checks every `/company/*` route as an anonymous user, a candidate, a company account with no company, the wrong role, and another tenant. A new company route without an entry in the matrix fails the suite.

## Documentation

- [Architecture](docs/architecture/README.md): overview, backend, data and tenancy, security, AI layer, matching engine, agents, frontend, infrastructure, quality
- [Data model & ER diagram](docs/data-model.md)
- [Permissions, tenancy & privacy](docs/permissions.md)
- [API contracts](docs/api-contracts.md)
- [Deployment (Render)](docs/deployment.md)
- [Decisions & milestone plan](docs/README.md)
