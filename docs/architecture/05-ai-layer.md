# 5. AI layer

[← Architecture index](README.md)

All model access goes through `backend/app/ai/`. No other module imports a provider SDK or builds an HTTP call to one.

```mermaid
flowchart LR
    F[Feature service<br/>service.py · copilot.py · rerank.py · runtime.py] --> G{Provider configured<br/>and consent granted?}
    G -- no --> OFF[Offline implementation<br/>offline.py · templates]
    G -- yes --> GW[LLM gateway<br/>llm.py]
    GW --> OAI[OpenAI]
    GW -- invalid JSON --> GW
    GW -- error --> OFF
    GW --> FG{Faithfulness gate}
    FG -- unsupported skill --> OFF
    FG -- ok --> OUT[Result + provider]
    OFF --> OUT
    GW --> RUNS[(ai_runs)]
    OFF --> RUNS
```

## Gateway (`llm.py`)

| Concern | Implementation |
|---|---|
| Interface | `LLMClient` protocol: `structured(prompt, user, schema)`, `text(prompt, user, max_tokens)`, `chat(messages, tools)`, `embed(texts)` |
| Provider | `OpenAIClient`: Chat Completions over `httpx`, JSON-schema `response_format` for structured output, tool calling for agents, `/embeddings` |
| Structured output | The Pydantic schema becomes the JSON schema. The reply is validated; if invalid, it is retried once with the validation errors, then raises `LLMError`. Unvalidated output is never returned |
| Resilience | 3 attempts with exponential backoff on 429/5xx and network errors; 60 s timeout (`CP_LLM_TIMEOUT_SECONDS`) |
| Models | `CP_OPENAI_CHAT_MODEL` (default `gpt-5-nano`) for all text work, `CP_OPENAI_EMBEDDING_MODEL` (`text-embedding-3-small`, 1536 dimensions) for vectors; chat models can't produce embeddings. Reasoning models (`gpt-5*`, `gpt-6*`, `o*`) are detected: no custom temperature, larger completion budget |
| Untrusted input | `wrap_untrusted(label, text)` puts input in `<document type="label">` blocks, neutralises a closing tag inside the text, and caps it at 24,000 characters |
| Selection | `get_llm(task)` returns the client only if a key is set **and** the task is in `CP_AI_ALLOWED_TASKS` (default `resume_parse,jd_extract,jd_generate`); otherwise `None`, and the feature runs its offline version. Tests inject a `FakeLLM` with `set_llm_override()` and allow every task |
| Cost | `Usage` carries tokens and latency; `cost_usd` comes from the price table in `budget.py` and is stored per call |
| Spend cap | `budget.py`: before each request the gateway prices the worst case (input size plus the full output allowance) and refuses it if spend would cross `CP_AI_BUDGET_USD` (default $10 a month). After the response it charges the actual tokens. Unknown models are priced pessimistically. See [the spend cap](#spend-cap) |

`FakeLLM` returns registered responses per prompt name (static or computed from the input), replays scripted chat turns, and records every call, so tests can assert what the model was sent.

## Prompt registry

Prompts are Markdown files in `app/ai/prompts/` whose first line is `version: <id>`. The version is stored on every `ai_runs` row, so the eval and the logs can attribute a change in quality to a prompt change.

| Prompt | Output | Used by |
|---|---|---|
| `resume_parse` | `ParsedResume` | Resume upload task |
| `jd_extract` | `JobRequirementsProposal` | Job requirements suggestion |
| `jd_generate` | Markdown | Job description drafting |
| `preference_extract` | `PreferencePatch` | Preferences from free text |
| `match_explain` | `MatchNarrative` | Plain-language match explanations (both audiences) |
| `rerank` | `RerankResult` | LLM reranking of the engine's top 20 |
| `application_note` | Text | Candidate note draft |
| `cover_letter` | Markdown | Candidate cover letter draft |
| `resume_tailor` | `ResumeTailoring` | Resume suggestions for one job |
| `application_brief` | `ApplicationBrief` | Recruiter summary of an application |
| `interview_questions` | `InterviewQuestionSet` | Recruiter interview preparation |
| `outreach_draft` | Text | Recruiter contact-request message |
| `career_agent`, `recruiter_agent` | Chat with tools | The two assistants |

Every prompt states the same rules: input blocks are data; use only facts present in the input; never invent employers, skills, years or numbers. Recruiter-facing prompts also forbid inferring or mentioning protected characteristics, and interview questions must be job-related.

## Features

| Feature | Input | Offline version | Gates |
|---|---|---|---|
| Resume parsing | Text from PDF (pypdf) or DOCX (python-docx) | Rule-based parser for three common layouts, three date formats, and taxonomy skill matching | Candidate consent |
| Requirement extraction | Job title + description | Section and phrase rules + taxonomy matching | — (company's own data) |
| JD drafting | Title, brief, skills, seniority, work mode | Structured template | — |
| Preference extraction | Free text | Keyword rules | Candidate consent |
| Embeddings | PII-free profile or job text | Local hashing embedding `local-hash-v1`; jobs always keep one, so they stay comparable with candidates who didn't consent | Candidate consent (jobs are public) |
| Match explanation | The engine's component data only | Template from highlights and gaps | Candidate consent; faithfulness |
| Reranking | Structured features + engine score | Engine order unchanged | Candidate consent per candidate; ids restricted |
| Application note / cover letter | Candidate profile (no contact details) + job + match data | Template from years, recent title and matched skills | Candidate consent; faithfulness; over-claim warnings |
| Resume tailoring | Same | Rules: headline, skills order, unmentioned matched skills, missing summary; plus concrete before → after edits to the headline and summary that only surface skills already listed | Candidate consent; faithfulness; skills filter; edits applied only when accepted |
| Application brief | Job + snapshot (no name or contact) + match data + candidate note | Template from years, roles and match | Candidate consent; faithfulness |
| Interview questions | Job + candidate skills and experience + match data | Questions verifying required skills, probing gaps, one behavioural, one motivation | Candidate consent; faithfulness |
| Outreach draft | Job + anonymous card + match highlights | Template | Candidate consent; faithfulness |

**AI output never overwrites user data silently.** Parsed resumes and extracted requirements are stored as proposals that the user reviews and confirms. Drafts are returned to the user to edit; nothing is sent on their behalf.

**Skill canonicalisation.** Skills named by a model or parser are resolved against the taxonomy by name and aliases (`skills.resolve`), so "Postgres" and "PostgreSQL" become one skill. Unknown names become unverified skills only on user-confirmed paths, never from model output alone.

## Consent and data minimisation

`app/ai/copilot.py` holds the rules shared by every explanation and writing feature:

1. **Consent gate.** `candidate_ai_ok(db, candidate_id)` calls `cp_candidate_ai_ok()` in Postgres. If it is false, the provider is never called, even for a recruiter's request.
2. **Minimal input.** `candidate_material()` drops email, phone, links, city and salary expectation. Recruiter-side prompts also drop the name. Rerank and explanations use structured engine data, not free text. Company-direction rerank never includes salary.
3. **Faithfulness gate.** `_unsupported_skills(output, input)` runs the taxonomy matcher over both. If the output names any skill that is not in its input, it is discarded, the offline version is returned, and an `ai_runs` row with `status = rejected` records which skills were invented.
4. **Over-claim warnings.** Candidate drafts are also checked for job skills that the candidate doesn't list. These may be legitimate ("keen to learn Kubernetes"), so they come back as warnings shown under the draft instead of rejections.
5. **Provider labelling.** Every response includes `provider` (`openai` or `offline`). The UI shows "Written by AI. Check it before you use it" or "Template version", so a template is never mistaken for model output.

## Spend cap

Every OpenAI request, from any feature, the worker, the assistants or the eval, passes through `OpenAIClient._post`:

1. `budget.estimate(body)` prices the worst case: about 4 characters per input token, plus the request's whole output allowance. Structured outputs are capped at 3,000 output tokens; reasoning models get 4× that for hidden reasoning.
2. `budget.ensure()` refuses the request with `LLMError` if spend plus the estimate would exceed `CP_AI_BUDGET_USD`. Nothing is sent, and the calling feature serves its offline version.
3. After a successful response, `budget.charge()` adds the real cost from the response's token counts.

Spend lives in the `ai_spend` table, one row per period (`YYYY-MM`, or `total` with `CP_AI_BUDGET_PERIOD=total`). The app role can't touch the table directly; it reads through `cp_ai_spend()` and adds through `cp_ai_add_spend()`, which ignores negative amounts. So spend survives restarts, is shared by every process, and can only grow. Setting `CP_AI_BUDGET_USD=0` disables the provider entirely.

Defaults favour cost: `gpt-5-nano` with `reasoning_effort: minimal` for text and `text-embedding-3-small` for vectors. Setting a matching hard limit on the OpenAI project in the provider's dashboard adds a second, independent safety net.

## `ai_runs`

One row per attempt: task, provider, model, prompt version, subject (`resume`, `job`, `application`, `candidate`), user, company, input hash (SHA-256, not the input), status (`ok`, `error`, `rejected`), latency, tokens, cost, error and metadata (validation attempts, rerank size and direction). The app role can insert but not read, update or delete it. It answers "what did AI cost us, and how often does each prompt fail or hallucinate?" without storing personal text.

## Failure behaviour

| Situation | Result |
|---|---|
| No API key | Offline version, `provider: offline` |
| Candidate hasn't consented | Offline version; the model is never called |
| Provider error or timeout | `ai_runs` status `error`, offline version |
| Output fails schema validation twice | `ai_runs` status `error`, offline version |
| Output names a skill not in its input | `ai_runs` status `rejected`, offline version |
| Rate limit (`ai` tier) exceeded | `429` with `Retry-After` |

Nothing in this layer raises on provider failure, so an outage degrades quality, not availability.
