# CareerPilot — Design Docs

| Milestone | Status |
|---|---|
| 1. Architecture and design | ✅ Approved 2026-11-28 |
| 2. Auth and RBAC | ✅ Complete: see [Milestone 2 notes](#milestone-2-implementation-notes) |
| 3. Candidate portal foundation | ✅ Complete |
| 4. Company portal foundation | ✅ Complete |
| 5. Resume and JD intelligence | ✅ Complete |
| 6. AI agents | ✅ Complete |
| 7. Semantic search | ✅ Complete (built before 6: the agents use it) |
| 8. Two-way matching engine | ✅ Complete |
| 9. Applications and recruitment workflows | ✅ Complete |
| 10. LLM evaluation and ranking benchmarks | ✅ Complete: see the [report](../eval/reports/latest.md) |
| 11. Testing, security, deployment | In progress |

| Doc | Contents |
|---|---|
| [architecture/](architecture/README.md) | The system as built, in ten parts: overview, backend, data and tenancy, security and privacy, AI layer, matching engine, agents, frontend, infrastructure, tests and evaluation |
| [data-model.md](data-model.md) | ER diagram, every table, application state machine, deletion and retention |
| [permissions.md](permissions.md) | Actors, permission map, resource rules, candidate privacy tiers, access grants, consent, tenant isolation (3 layers), sensitive actions, audit events, rate limits |
| [api-contracts.md](api-contracts.md) | REST conventions, every endpoint with role and request/response shape, key schemas, SSE event protocol |

## Key design decisions

| # | Decision | Alternatives considered | Rationale |
|---|---|---|---|
| D1 | Modular monolith (one FastAPI codebase + Celery workers) | Microservices | One database and one deploy keep transactions, tenancy and tests simple. Module boundaries leave room to split later |
| D2 | One Next.js app for both portals | Two apps | Shared auth, components and API client. Route groups plus middleware separate the portals |
| D3 | Our own JWT + rotating refresh tokens in HttpOnly cookies, roles read from the DB per request | Auth0 / Clerk / Supabase Auth | No vendor lock-in, full control over RBAC, role revocation takes effect instantly. Shows the security work in the code |
| D4 | Company context taken from membership (`/company/...`), not from the URL | `/companies/{id}/...` | Removes a whole class of cross-tenant ID-substitution (IDOR) bugs |
| D5 | App-layer tenant filter **plus** PostgreSQL RLS | App layer only | Defence in depth: a missing filter fails closed |
| D6 | Candidates private by default; anonymised cards when discoverable; full profile only through an access grant (apply / accepted contact request) | Fully public profiles | Meets the requirement that private candidate data is never exposed to unauthorised companies |
| D7 | Matching scores come from deterministic features; the LLM is used for extraction and optional explanation wording only | LLM-as-ranker | Explainable, cheap, fast, testable, and resistant to prompt injection in resumes. LLM reranking is evaluated as an option in Milestone 10 |
| D8 | pgvector inside the main Postgres | Pinecone / Qdrant | Filters and vectors in one SQL query, one fewer system. Fine at this scale (≪1M vectors) |
| D9 | AI outputs are proposals that the user confirms | Auto-apply | Data integrity; users trust what they reviewed |
| D10 | Agent write tools go through `pending_action` + explicit confirm | Direct execution | Meets the requirement that sensitive actions need confirmation |
| D11 | One account type per identity (candidate *or* company member) | Dual-role accounts | Keeps privacy and tenancy boundaries simple |
| D12 | Two company roles in v1: `admin`, `recruiter` | Adding `hiring_manager` and `viewer` | Meets the spec. The permission map makes more roles a small change later |

## Milestone plan

Each milestone ships: architecture notes → backend → tests → API verification → frontend → E2E → docs.

| # | Milestone | Exit criteria |
|---|---|---|
| 1 | Architecture and design | These docs approved |
| 2 | Auth and RBAC | Compose stack runs; register, login, refresh, logout; company creation and invitations; permission map; RLS; security test suite green |
| 3 | Candidate portal foundation | Onboarding, profile CRUD, skills taxonomy and autocomplete, preferences, privacy, consents, resume upload (no AI yet) |
| 4 | Company portal foundation | Company profile, members, job CRUD and lifecycle, manual requirements, public job pages, landing page |
| 5 | Resume and JD intelligence | LLM gateway, resume parsing → review → apply, JD extraction and generation, preference extraction, `ai_runs` |
| 6 | AI agents | Agent runtime, both agents' tools, SSE chat UI, confirmation cards, memory |
| 7 | Semantic search | Embedding pipeline, HNSW indexes, hybrid job search, talent search with anonymised cards |
| 8 | Two-way matching engine | Scoring framework, gates, explanations, recommendations both ways, skill-gap analysis, recommendation logs |
| 9 | Applications and recruitment workflows | Apply flow, access grants, contact requests, pipeline board, bulk actions, interviews, notes, notifications, funnel analytics, audit log UI |
| 10 | LLM evaluation and ranking benchmarks | Datasets + gold labels; parsing/extraction F1; NDCG@10 / MRR / P@k for ranking ablations (keyword vs vector vs hybrid vs hybrid + LLM rerank); explanation faithfulness; agent tool-use and confirmation-compliance scenarios; report |
| 11 | Testing, security, deployment | Full E2E suite, security review, production deploy, seeded demo accounts, docs, demo video script |

**Eval datasets.** Synthetic but realistic data: about 60 resumes and 30 JDs, generated and then corrected by hand, with field-level gold labels. Ranking is evaluated on 30 jobs × 60 candidates with graded relevance labels (0–3). No real people's data is used. The same synthetic set is reused as the seed for the demo accounts.

## Milestone 2 implementation notes

Built:
- Auth: register, login, rotating refresh with reuse detection (plus a 20 s grace window for parallel tabs), logout of the whole session family, email verification, password reset (signs out every device), and CSRF double-submit.
- RBAC: `app/core/permissions.py`. Request context: `app/core/context.py`. Company endpoints use one dependency alias per permission.
- Tenancy: RLS policies in migration `0001`. The `after_begin` hook in `app/core/db.py` copies the tenant context into transaction-local settings.
- Companies, members and invitations, the audit log (append-only at the database-grant level), and Redis rate limiting.
- Web: landing page, auth pages, onboarding (create company), invitation acceptance, both portal shells, and company settings (team, invitations, audit log).

Deviations from the design, and why:
- `middleware.ts` became **`proxy.ts`**, because Next.js 16 renamed it. Besides routing anonymous visitors to login, it also renews an expired access token from the refresh cookie before Server Components render.
- The refresh cookie path is `/`, not `/api/v1/auth`, so the proxy can see it on page navigations. It is still HttpOnly and SameSite=Lax, and only the refresh and logout endpoints read it.
- `candidate_profiles` exists in a minimal form (visibility, search status), because RLS and `Me` need the candidate id. Profile fields arrive in Milestone 3.
- Added an admin-only `member:view_invitations` permission for `GET /company/invitations`.

Defaults chosen for questions not yet answered: local Docker Compose only (deployment comes in Milestone 11), salaries stored with a currency code and seeded in USD, and Mailpit for email.

## Milestone 3 implementation notes

- Candidate profile, experience, education, skills (normalised against a seeded taxonomy of 170 skills with aliases; unknown skills are kept as *unverified* and never offered in autocomplete), preferences with dealbreakers, privacy (consent-gated discoverability), consents, blocked companies, data export and account deletion.
- Resumes are stored in Postgres (`resume_files`, separate from metadata) instead of S3, so the app runs on hosts without persistent disks. The file type is sniffed from content. Files are served only through authorised API endpoints, which replace the pre-signed URLs in the original design. Can swap to S3 later behind the same service.
- `app/core/tasks.py`: background tasks run *inline* (Render free), via *Celery* (compose), or *eager* (tests).
- RLS: every candidate-owned table has an owner-only policy keyed on `app.candidate_id`.
- Frontend form ids use `useId()`: Next 16 keeps visited routes mounted, so name-based ids collided across pages.

## Milestone 4 implementation notes

- Jobs: draft → published ⇄ closed → archived. Publishing requires confirmed requirements (at least one required skill) and a description of 50 or more characters. Only admins archive jobs or delete drafts. Every transition is audited.
- Public job search (keyword for now; semantic search arrives in Milestone 7) with keyset pagination. Hidden salaries are never returned. A candidate's saved jobs are private to them.
- RLS: companies see all their own jobs; everyone sees only published jobs; `job_skills` follow their job.
- `CP_RATE_LIMIT_SCALE` multiplies every rate limit. It is 1 in production and 10 in the local Compose stack, so E2E runs that create many accounts from one IP still pass.
- Next 16: `usePathname()` counts as request data on dynamic routes, so the nav's active-state component sits inside `<Suspense>`.

## Milestone 5 implementation notes

- **LLM gateway** (`app/ai/llm.py`):
  - Uses OpenAI Chat Completions with JSON-schema structured outputs, validated by Pydantic. An invalid reply is retried once with the validation error.
  - Transient errors get bounded retries.
  - Prompts are versioned files in `app/ai/prompts/`. Untrusted text is wrapped in `<document>` blocks.
  - `FakeLLM` drives the tests.
- **Offline fallback for every task** (`app/ai/offline.py`): deterministic heuristics over the skills taxonomy. They are used when no `CP_OPENAI_API_KEY` is set, when the provider fails, or when the candidate has not granted `ai_processing` consent. In that last case the resume never leaves the server.
- **`ai_runs`**: one row per AI call, recording provider, model, prompt version, tokens, latency, cost and an input *hash* (never the text). The app role has INSERT only.
- **Resume pipeline:** upload → background `parse_resume` (Celery locally, inline on Render free) → status `parsed` → the candidate reviews and imports. Importing adds roles, education and skills. It never overwrites profile basics unless asked.
- **Background tasks** receive the enqueuing request's tenant context and run under the same RLS as the API. No worker role bypasses RLS.
- **Job tools:** "Draft with AI" generates a description, and "Suggest from description" stores a requirements *proposal*. Confirmed requirements change only when the recruiter confirms.
- **Deviation:** JD generation returns JSON rather than SSE. Drafts are short, and the agent chat in Milestone 6 is where streaming matters.

## Milestones 7–8 implementation notes

- **Embeddings** (`app/modules/matching/embedding.py`):
  - Each candidate and job gets two 1536-dimensional vectors, `profile` and `titles`, in pgvector with HNSW (cosine) indexes.
  - Candidate text excludes name, contact details, links and employer names. It reaches OpenAI only with `ai_processing` consent; otherwise the candidate is embedded locally.
  - A model mismatch makes the semantic component neutral (0.5) rather than comparing incompatible vectors.
  - A content hash skips re-embedding when nothing changed.
- **Matching engine** (`app/modules/matching/engine.py`):
  - Pure functions, versioned as `rank-v1`, with six components and per-direction weights, as in architecture §3.4.
  - Gates: published, company not blocked, dismissed (candidate direction only), and every candidate dealbreaker in both directions.
  - Related-skill credit comes from the taxonomy's parent links. Explanations are derived only from component data.
- **Retrieval:** vector nearest neighbours, plus skill overlap, plus recency, then exact scoring of the pool.
- **Logging:** served rankings go to `recommendation_logs`, which is insert-only for the app role.
- **Company visibility in Postgres:** `cp_company_can_view()` (`SECURITY DEFINER`) lets companies read only discoverable, still-looking candidates who haven't blocked them. Resumes and block lists are never company-readable.
- **Anonymised cards:** built from structured fields only (no free-text headline). Tests assert that name, employer, phone and city never appear in company responses.
- **Other features:** hybrid job search (60% semantic, 40% keyword), skill-gap analysis using counterfactual re-scoring ("adding X lifts these jobs from A to B"), and dismissals.
- **Fix:** server-side API calls now forward the visitor's CSRF token, which read-style POSTs such as talent search need.

## Milestone 9 implementation notes

- **State machine** (`app/modules/applications/service.py`, `TRANSITIONS`): applied → screening → shortlisted → interviewing → offer → hired, with rejected and withdrawn as terminal states (an admin can reopen a rejected application to screening). Every move writes an `application_events` row and an audit entry.
- **Candidates see coarse statuses** (submitted, in review, interviewing, offer, hired, not selected, withdrawn), never internal stages, notes or rejection reason codes.
- **Access grants:** applying, or accepting a contact request, grants that company the full profile. The candidate can revoke the grant in Settings. `cp_company_has_grant()` enforces it in RLS.
- **Notifications** are written through `cp_notify_company()` (`SECURITY DEFINER`), so a candidate's action can notify company members without reading company rows.
- **Interviews** (kind, time, location, outcome) move the application to interviewing. The candidate sees upcoming interviews (time, kind, link), never feedback.
- **Bulk transitions** apply per application and report a per-item result; invalid moves don't abort the batch.
- **Analytics:** stage-reach funnel, conversion and median days in stage per job, shown as a single-series bar chart with a table view.

## Milestone 6 implementation notes

- **Runtime** (`app/modules/assistant/runtime.py`): a tool loop over a registry of typed tools (Pydantic arguments, required permission, read or write). The model only sees tools the caller may use.
- **Writes need confirmation:** a write tool creates a `PendingAction` (expires after 10 minutes) and the UI shows a confirmation card. Confirming re-checks permissions and runs it once; other users can't confirm it.
- **Streaming:** SSE events `tool.started`, `tool.completed`, `action.proposed`, `message.delta`, `message.completed` and `error`; at most a fixed number of tool steps per turn.
- **Privacy:** conversations, messages and memories are owner-only under RLS. Tool output is passed to the model as data, never as instructions.
- **No API key:** an offline intent router handles common requests, so the chat works in local development and CI.
- **Deviation:** long-term memory is limited to explicit "remember that…" facts the user can view and delete. There is no automatic summarisation.

## Milestone 10 implementation notes

- `backend/app/eval/` builds synthetic datasets from a fixed seed: 60 resumes in 3 layouts and 3 date formats, rendered to PDF; 30 job descriptions; and a 30 × 60 graded relevance set. No real people's data is used.
- `uv run python -m app.eval.run [--provider openai]` writes [eval/reports/latest.md](../eval/reports/latest.md) and a JSON twin.
- **Results (offline provider):**
  - Resume skills F1 0.97 and experience recall 1.0.
  - JD skill precision 0.83 and recall 1.0.
  - 100% explanation faithfulness.
- **Ranking:** company → candidate NDCG@10 is 0.96 for `rank-v1`, against 0.92 for the best baseline. Candidate → job is weaker, at 0.91 against 0.96 for keyword overlap, because the rubric ignores the location and salary preferences the engine weights. That is the next tuning target, and the LLM-rerank ablation is still to do.
- The same generator feeds `app/seed.py`, which seeds the demo accounts through the public API so that every RLS and permission path is exercised.

## LLM features (post-Milestone 10)

- **Match explanations:** plain-language "why this fits", written only from the engine's component data, for candidates and recruiters.
- **Reranking:** an opt-in (`?rerank=true`) LLM judgement over the engine's top 20 (`rerank-v1`). The final score is 0.6 × engine + 0.4 × model. The model sees structured features and opaque ids only, and ids it invents are ignored.
- **Candidate writing:** application note, cover letter and resume tailoring. Tailoring can only "emphasise" skills the candidate lists; anything else becomes a gap.
- **Recruiter writing:** application brief, interview questions (lawful, job-related; at least one behavioural) and outreach drafts. The candidate's note is passed as untrusted data, so injected instructions are ignored.
- **Shared rules** (`app/ai/copilot.py`):
  - Candidate consent gates every provider call.
  - Every output passes the skills faithfulness gate.
  - Offline templates are the fallback for no key, no consent, provider errors and rejected output.
- **Both agents** get the same tools: `draft_application_text`, `resume_tailoring`, `brief_application` and `interview_questions`. `draft_outreach` now uses the consent-aware writer.
- **Eval:** `--provider openai` adds the `engine_rank_v1 + llm_rerank` ablation and an LLM explanation faithfulness rate to the report.

## Open questions (need your input)

1. ~~Production hosting~~: decided. Render all-in-one (`render.yaml`); see [deployment.md](deployment.md).
2. **Budget.** OpenAI spend for development, eval runs and the live demo. Default daily token caps are in permissions.md §8. Hosting free tiers sleep; paid tiers cost about $20–40/month.
3. **Market and locale.** Single currency and country set to start (e.g. US/USD, or India/INR), or multi-currency from day one? This affects salary matching and seeded data.
4. ~~Email~~: decided. Resend in production, Mailpit locally.
5. **Demo video.** I can't record a video. I can provide a scripted Playwright walkthrough that records screen video plus a narration script; you would record or voice the final video.
