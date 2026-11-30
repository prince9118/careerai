# 6. Matching engine

[← Architecture index](README.md)

One scoring framework serves both directions: **candidate → jobs** (recommendations) and **company → candidates** (top matches for a job). Each direction has its own weights. The engine (`app/modules/matching/engine.py`) is pure Python over plain dataclasses. It has no database access and no model calls, so it is fast, deterministic and unit-testable. Every result carries `ranking_version` (`rank-v1`, or `rank-v1+rerank-v1` after an LLM rerank).

```mermaid
flowchart LR
    S[Subject<br/>candidate or job] --> RET[1 · Retrieve pool]
    RET --> FEAT[2 · Load features<br/>under the caller's RLS]
    FEAT --> GATE[3 · Hard gates]
    GATE --> SC[4 · Six components<br/>weighted sum]
    SC --> EXP[5 · Explanation<br/>highlights + gaps]
    EXP --> RR{6 · ?rerank=true}
    RR -- yes --> LLM[LLM rerank of top 20<br/>blended 60/40]
    RR -- no --> LOG
    LLM --> LOG[(recommendation_logs)]
```

## 1. Retrieval

The engine scores a candidate pool, never the whole table. The pool is the union of three sources:

| Source | Candidate → jobs | Company → candidates |
|---|---|---|
| Vector nearest neighbours (HNSW, cosine) | Top 200 published jobs by the candidate's `profile` vector | Top 200 candidates by the job's `profile` vector, same embedding model |
| Skill overlap | Top 200 published jobs sharing the most skills | Top 200 candidates sharing the most required or preferred skills |
| Recency | 100 most recently published jobs | 100 most recently updated profiles |

The company-side pool is then loaded **through RLS**, so candidates the company may not see (private, not looking, or blocked) simply don't come back. That rule is enforced by `cp_company_can_view`, not by the engine.

## 2. Features

`features.py` builds `CandidateFeatures` and `JobFeatures`:

- skills (taxonomy ids with years and parent links), total years, seniority
- desired and recent titles, country and city, work modes, relocation
- salary expectations, employment types, industry include and exclude lists, dealbreakers
- blocked companies, dismissed jobs
- `profile` and `titles` vectors with their embedding model

`own=True` (the candidate's own view) also loads blocks and dismissals.

Embeddings are built from PII-free text: headline, summary, titles, skills and experience descriptions, without name, contact details, links or employer names.

**Two embedding spaces.** Vectors from different models are never compared, so the system keeps everyone comparable this way:

| Entity | Vectors stored |
|---|---|
| Candidate | One space. OpenAI `text-embedding-3-small` with `ai_processing` consent and a working provider; otherwise local `local-hash-v1` |
| Job | **Every space in use**: always local, plus OpenAI when a provider is configured. Job text is public, so no consent applies. `job_embeddings` is keyed by `(job_id, kind, model)` |

- Scoring compares a candidate with the job's vector **in the candidate's space** (`JobFeatures.profile_vec_for`). Only a pair with no common space gets the neutral 0.5.
- The company-side shortlist and talent search run one nearest-neighbour query per space, so candidates without consent are found as well as the rest. Talent-search similarities are rescaled per model before merging.

**Content hashes.** Each vector stores a hash of its text **and the model that actually produced it**. Refresh is skipped only when the stored vector came from the model that would be used now. A vector that fell back to local (provider down, no credit) is therefore retried on the next refresh, and a candidate who withdraws consent moves back to local vectors. `python -m app.cli reembed` refreshes everything at once, for example after adding an API key or credit; it runs the normal embed tasks, so consent and RLS still apply.

## 3. Gates

A gated pair gets score 0, band `excluded`, and a `gated` reason. **Candidate dealbreakers apply in both directions**, so a company is never shown a candidate for a job that candidate said they don't want.

| Gate | Applies |
|---|---|
| Job not published (company previews of drafts set published) | both |
| Company blocked by the candidate | both |
| Job dismissed by the candidate | candidate → jobs |
| Dealbreaker: work mode, salary (only when the job discloses a comparable salary), employment type, excluded industry, location (non-remote, not in preferred countries, not relocating) | both |

Missing must-have skills are **not** a gate. They lower the score and are listed as gaps, so candidates can see stretch roles and recruiters can see near misses.

## 4. Components

Each component returns a score in [0, 1] plus the data that justifies it.

| Component | Rule |
|---|---|
| `semantic` | Cosine of the profile vectors, rescaled from a per-model calibrated range to [0, 1]. Neutral 0.5 if a vector is missing or the models differ |
| `skills` | (Σ required credit + 0.5 · Σ preferred credit) / (n_req + 0.5 · n_pref). Full credit for the skill; `years / min_years` (floor 0.4) when below a stated minimum; 0.85 when years are unknown; 0.5 for a related skill (the candidate has a child of the required skill, such as FastAPI for Python, or its parent), reported as `partial`. Neutral 0.5 when the job has no requirements |
| `experience` | 1.0 inside [min, max]; linear decay below min; mild decay above max + 3 years, floor 0.7 |
| `role` | 0.7 × title overlap (desired and recent titles vs job title) + 0.3 × seniority distance score |
| `location` | Remote job: 1.0, or 0.6 if the candidate prefers on-site or hybrid. Otherwise same city 1.0; same country 0.75 if willing to relocate, else 0.5; other country 0.6 if relocating, else 0. A work-mode mismatch halves it |
| `preferences` | Mean of salary fit (1 / 0.5 / 0), employment-type fit and industry fit. Unknowns count 0.5 |

**Weights**

| Component | Candidate → job | Company → candidate |
|---|---|---|
| semantic | 0.20 | 0.15 |
| skills | 0.25 | 0.35 |
| experience | 0.10 | 0.20 |
| role | 0.15 | 0.15 |
| location | 0.15 | 0.05 |
| preferences | 0.15 | 0.10 |

Bands: strong ≥ 0.75, good ≥ 0.60, fair ≥ 0.45, weak below.

## 5. Explanations

`explain()` turns the component data into up to six highlights and eight gaps, so every claim can be traced to a number:

```json
{
  "score": 0.82, "band": "strong", "ranking_version": "rank-v1",
  "components": {
    "skills": {"score": 0.86, "matched": ["Python", "PostgreSQL"], "partial": [],
               "missing_required": [], "missing_preferred": ["Kubernetes"], "weight": 0.35},
    "experience": {"score": 1.0, "candidate_years": 6, "required_min": 4, "required_max": 10}
  },
  "highlights": ["Has 2 of 2 required skills", "Matching skills: Python, PostgreSQL",
                 "6 years of experience (role asks for 4–10)"],
  "gaps": ["Kubernetes (nice to have)"]
}
```

The **plain-language explanation** (`POST …/match-explanation`) is an LLM paraphrase written only from this object. It passes the faithfulness gate in the [AI layer](05-ai-layer.md#consent-and-data-minimisation), and falls back to a template built from the same highlights and gaps.

### Point-by-point detail and the set-aside list

`detail()` turns the same component data into three lists for the matches page, each point with its evidence (`source` is `profile` or `posting`, plus a short `quote`):

- **fits:** matched skills with years, experience inside the asked range, location, preferences met, relevant titles.
- **missing:** required and nice-to-have skills not listed, related-skill partial matches, experience below the range, location or preference mismatches.
- **check:** what the posting doesn't say but you care about (pay against your minimum, an unstated location, no listed skills, a work mode outside your preference).

Jobs gated by a candidate dealbreaker are not dropped silently. `GET /candidates/me/recommendations/set-aside` returns them ranked by the score they would have had, each with `gated_reason`, for example "The role is onsite; you only want remote." The UI groups them by the rule they broke.

## 6. LLM reranking (optional)

`?rerank=true` on either recommendation endpoint sends the engine's top 20 to the `rerank` prompt (`app/modules/matching/rerank.py`):

- **Input:** the anchor (job facts, or the candidate's own facts) and the options as structured facts plus their engine score. Options get opaque ids (`o0`, `o1`, …). There are no names, employers or free text, and company-direction prompts include no salary.
- **Consent:** in the candidate direction the candidate's own consent is required. In the company direction only consenting candidates are sent; the rest keep their engine score.
- **Output:** a 0–100 score and a short reason per id. Unknown or duplicate ids are ignored.
- **Blend:** `final = 0.6 × engine + 0.4 × model`. The match gains `rerank: {score, reason, engine_score}`. The engine stays the source of truth, and a manipulated model judgement can move a result but can't create one.
- **Failure:** any error leaves the engine order unchanged.

The evaluation runs the same code as an ablation (`engine_rank_v1 + llm_rerank`) when run with `--provider openai`.

## 7. Skill-gap analysis

For a candidate's top 50 jobs (or one target job or title), the service collects missing skills. It then **re-scores each job with the skill added** (`with_extra_skill`, a counterfactual) and ranks skills by how much they would lift matches, for example "Kubernetes would take *Platform Engineer* from 62 to 74".

## 8. Hybrid job search

Candidate job search blends semantic similarity (query embedding vs job vectors) with keyword hits (title hit 1.0, other field 0.6) as `0.6 × semantic + 0.4 × keyword`. Pure semantic hits must clear 0.25, so unrelated jobs don't pad the results.

## 9. Logging and versioning

Every served ranking writes one multi-row insert to `recommendation_logs`: direction, subject, item, rank, final score, `ranking_version` and per-component scores. The app role can insert but not read these rows. They exist for offline evaluation, regressions and future A/B tests. Weights live in code next to `RANKING_VERSION`, and changing them means bumping the version.

**Deviation from the design:** recommendations are computed on request rather than cached in Redis or precomputed nightly. With the retrieval pool capped, a ranking takes tens of milliseconds, and computing on request avoids stale results after profile edits.
