# 10. Quality: tests and evaluation

[← Architecture index](README.md)

## Test layers

| Layer | Tooling | Scope |
|---|---|---|
| Unit | pytest | Engine components, gates, explanations, the permission map, token and cookie helpers, offline parsers, config validation |
| API integration | pytest + `httpx.AsyncClient` against the ASGI app and a **real** Postgres + pgvector | Every endpoint: happy path, validation, authorization, state machines |
| Row-Level Security | pytest + raw SQL as the app role | Policies hold with the application's filters removed |
| Security matrix | Generated from the app's routes | Every `/company/*` route × anonymous / candidate / no company / wrong role / other tenant / allowed role |
| AI | `FakeLLM` (scripted, records calls) | Consent gating, data minimisation (asserting what the model was sent), faithfulness rejections, fallbacks, rerank blending, agent tool use and confirmation |
| End to end | Playwright (Chromium) against the Compose stack | Real browser journeys across both portals |
| Evaluation | `python -m app.eval.run` | Quality metrics for parsing, extraction, ranking and explanations |

The backend has 396 tests in 19 files, and they run against a database migrated with the real Alembic migrations. Tests run as the non-owner app role, so RLS is part of every test, not a special case.

### Fixtures that make this practical

- `actors`: two companies, each with an admin and a recruiter (joined through real email invitations), plus a candidate, a company account without a company, and an anonymous client.
- `make_job`, `make_application`: build realistic state through the public API.
- Eager tasks: background work completes before the request returns, so tests can assert on parsed resumes and embeddings.
- `NoopRateLimiter` by default, plus a `limiter` fixture for rate-limit tests.
- A memory email backend whose outbox gives tests verification, reset and invitation tokens.
- A clean database per test: tables are truncated, and the skills taxonomy is re-seeded once per session.

### What the security tests prove

- **Cross-tenant ids return 404** on every company route that takes an id.
- **Candidate redaction:** company responses for anonymous candidates never contain the name, employer, phone or city (asserted on raw JSON).
- **RLS without app filters:** with only the tenant context set, other tenants' rows are invisible and append-only tables reject updates.
- **Refresh-token reuse** revokes the whole family. Logout and member removal end access on the next request.
- **CSRF:** unsafe methods without a matching token are rejected.
- **Agent safety:** invalid arguments and out-of-scope tools are refused. Write tools only create pending actions, which other users can't confirm, and which can't be confirmed twice or after expiry. Conversations are private.
- **AI privacy:** without consent the model is never called (`FakeLLM.calls == []`). Prompts never contain contact details. Candidate notes arrive wrapped as untrusted documents. Company-direction rerank sends only consenting candidates and no salary.

## End-to-end journeys

| Spec | Journey |
|---|---|
| `auth` | Register, verify email, portal isolation, logout and login, wrong password, transparent token renewal by the proxy |
| `company` | Create a company, invite a recruiter who joins, audit log shows it |
| `candidate-profile` | Build a profile, upload a resume, become discoverable |
| `jobs` | Recruiter publishes; candidate finds and saves; closed jobs disappear from search |
| `ai` | Resume parsed by the worker and imported after review; recruiter drafts a JD and accepts suggested requirements |
| `matching` | Candidate sees an explained recommendation and skill gap; recruiter sees the anonymous candidate |
| `hiring` | Apply → notification → shortlist → interview (candidate sees it) → note → offer → analytics |
| `ai-tools` | Plain-language explanation, cover letter, resume tailoring, AI-drafted application note, recruiter summary and interview questions |

E2E runs against whatever provider the stack has. CI has no key, so it proves every AI feature works end to end on its offline version.

## Evaluation harness

`backend/app/eval/` generates synthetic, labelled data from a fixed seed (no real people's data) and scores the system. Each run writes [eval/reports/latest.md](../../eval/reports/latest.md) and a JSON twin.

| Suite | Data | Metrics |
|---|---|---|
| Resume parsing | 60 resumes in 3 layouts and 3 date formats, rendered to PDF and read back | Name and email accuracy, experience count and recall, start-year accuracy, education recall, skills precision / recall / F1, latency, failures |
| JD extraction | 30 job descriptions in 3 phrasings with required and nice-to-have sections | Skills P / R / F1, importance, years range, salary, work mode |
| Ranking | 30 jobs × 60 candidates with graded relevance 0–3 from a recruiter-style rubric | NDCG@10, MRR, P@5 for both directions; baselines: keyword Jaccard, embedding only, skills only, `rank-v1` |
| Explanation faithfulness | Every job × candidate pair (1,800) | Share of explanations that name only real skills, never list an existing skill as missing |
| LLM (with `--provider openai`) | Same ranking queries; 60 explanation pairs | `rank-v1 + llm_rerank` ablation through the production rerank code; LLM explanation faithfulness rate |

Latest offline results (seed 7):

- **Parsing:** skills F1 0.97 and experience recall 1.0.
- **JD extraction:** skill precision 0.83 and recall 1.0.
- **Explanations:** 100% faithful.
- **Ranking:** company → candidate NDCG@10 is 0.96 for `rank-v1`, against 0.92 for the best baseline. Candidate → job is 0.91 against 0.96 for keyword overlap. The rubric ignores the location and salary preferences that the engine weights in that direction, so that comparison is the open tuning target.

Caveats, also listed in the report:

- Synthetic data is cleaner than real resumes, so parsing scores are an upper bound for the offline parser.
- The relevance rubric, like the engine, values skill coverage, which favours the engine. The suite is most useful for ablations and regressions, not as an absolute claim.

## Keeping test costs at zero

- Backend tests replace the provider with `FakeLLM` (or a mock HTTP transport for gateway tests), so they never call OpenAI.
- CI has no API key, so the E2E job exercises every offline path for free.
- Locally, the E2E suite uses whatever key the stack has. To run it for free: `CP_OPENAI_API_KEY= docker compose up -d api worker`, then run Playwright.
- `--provider openai` evals default to small samples (12 resumes, 10 job descriptions, 10 × 30 ranking) and print the spend for the run. The monthly cap applies to them like everything else.

## Running everything

```bash
cd backend && uv run ruff check . && uv run mypy app && uv run pytest
cd apps/web && npm run lint && npm run typecheck && npm run build
docker compose up -d --build --wait && cd apps/web && E2E_BASE_URL=http://localhost:3000 npx playwright test
cd backend && uv run python -m app.eval.run                    # offline
cd backend && uv run python -m app.eval.run --provider openai  # with CP_OPENAI_API_KEY
```
