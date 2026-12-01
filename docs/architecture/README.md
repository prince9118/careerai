# CareerPilot architecture

CareerPilot is a two-sided recruitment platform. Candidates find roles that fit them, and companies find candidates who fit their jobs. Both sides share one backend, one identity system and one explainable two-way matching engine. LLMs read documents, write drafts, explain matches and power two chat agents. A deterministic engine decides every score, and every AI feature still works when no model is available.

These documents describe the system **as built**. The original pre-implementation design (Milestone 1) is kept in git history; where the build departed from it, the departure is called out.

## Contents

| # | Document | What it covers |
|---|---|---|
| 1 | [System overview](01-system-overview.md) | Containers, request paths, repository layout, module shape |
| 2 | [Backend](02-backend.md) | FastAPI app, request lifecycle, `RequestContext`, errors, rate limiting, background tasks, email, CLI |
| 3 | [Data and tenancy](03-data-and-tenancy.md) | PostgreSQL + pgvector, the schema by domain, Row-Level Security, `SECURITY DEFINER` functions, migrations |
| 4 | [Security and privacy](04-security-and-privacy.md) | Sessions, CSRF, RBAC, three-layer authorization, candidate privacy tiers, consent, audit |
| 5 | [AI layer](05-ai-layer.md) | LLM gateway, prompts, structured outputs, offline fallbacks, consent gating, faithfulness gate, every AI feature |
| 6 | [Matching engine](06-matching-engine.md) | Retrieval, six scoring components, gates, explanations, skill gaps, LLM reranking, logging |
| 7 | [Agents](07-agents.md) | Agent runtime, tool registry, confirmation of writes, streaming, memory |
| 8 | [Frontend](08-frontend.md) | Next.js 16 App Router, proxy, portal gating, typed API client, routes |
| 9 | [Infrastructure](09-infrastructure.md) | Docker Compose, Render deployment, CI, seeding |
| 10 | [Quality: tests and evaluation](10-quality.md) | Test layers, the security matrix, E2E journeys, the evaluation harness |

Related reference docs: [data model](../data-model.md) · [permissions](../permissions.md) · [API contracts](../api-contracts.md) · [deployment](../deployment.md) · [milestones and decisions](../README.md) · [evaluation report](../../eval/reports/latest.md)

## The system on one page

![CareerPilot architecture diagram: users, the Azure VM services, external providers and the delivery pipeline](architecture.svg)

The same system as a component view:

```mermaid
flowchart LR
    B[Browser] --> WEB

    subgraph WEB["Next.js 16 (apps/web)"]
        PX[proxy.ts<br/>token renewal + route guard]
        RSC[Server Components<br/>candidate & company portals]
    end

    WEB -- "/api/* same-origin rewrite" --> API

    subgraph BE["FastAPI modular monolith (backend)"]
        API[REST /api/v1 + SSE]
        AI[AI layer<br/>gateway · prompts · offline fallbacks]
        ME["Matching engine<br/>rank-v1 (+ rerank-v1)"]
        AG[Agent runtime<br/>career + recruiter]
    end

    W[Celery worker<br/>resume parsing · embeddings]

    API --> PG[(PostgreSQL 16 + pgvector<br/>RLS on every tenant table)]
    API --> R[(Redis<br/>rate limits · task broker)]
    R --> W
    W --> PG
    AI -. "only with consent" .-> OAI[OpenAI<br/>chat · structured outputs · embeddings]
    W -. "only with consent" .-> OAI
```

## Principles the code follows

1. **The database is the last line of tenant isolation.** Every company-owned and candidate-owned table has Row-Level Security, and the API connects as a role that cannot bypass it. A query that forgets its filter returns nothing instead of leaking data.
2. **Context comes from the session, never from the URL.** A company's id is derived from the caller's membership, so cross-tenant id substitution returns 404.
3. **Scores are deterministic; language is generated.** The matching engine is pure, versioned Python. LLMs extract, explain, draft and optionally re-rank, but they never decide alone and never see more than the caller may.
4. **AI is optional at runtime.** Each feature has an offline implementation. No key, no consent, a provider error or an unfaithful output all fall back to it, and the response says which version you got.
5. **A candidate's consent follows their data.** Candidate data reaches the model provider only if that candidate allowed AI processing, whoever is asking.
6. **Agents act as the user, never above them.** Tools call the same services as the REST API. Anything that changes state becomes a pending action the user confirms.
7. **Everything is measured.** Every LLM call is logged in `ai_runs`. Every served ranking goes to `recommendation_logs`. An evaluation harness scores parsing, extraction, ranking and explanation faithfulness.

## Key decisions

| Decision | Chosen | Instead of | Why |
|---|---|---|---|
| Service shape | Modular monolith + one worker | Microservices | One deployable and one database keep transactions, tenancy and tests simple; module boundaries allow a later split |
| Tenant isolation | App checks **and** Postgres RLS | App checks only | Defence in depth: a missed filter can't leak |
| Auth | Own JWT + rotating refresh cookies | Third-party IdP | Full control over session semantics, same-origin cookies, no vendor in the critical path |
| Vector store | pgvector (HNSW) in the main DB | A separate vector DB | Joins and filters with relational data in one query, one backup, one RLS model |
| Ranking | Deterministic engine, optional LLM rerank blended at 40% | LLM-as-ranker | Explainable, cheap, testable, resistant to prompt injection in resumes |
| Resume storage | `resume_files` bytea table (5 MB cap) | S3 bucket | Same RLS and backups as the metadata; no extra service to run. Revisit at scale |
| AI fallback | Deterministic offline implementations | Hard dependency on the provider | The product works in CI, locally and during outages; also covers non-consenting candidates |
