# CareerPilot evaluation report

Generated 2026-11-28 20:11 UTC · provider: **offline** · seed 7

## 1. Resume parsing (end to end: PDF → text → structured profile)

60 synthetic resumes in 3 layouts and 3 date formats, rendered to PDF and read back with pypdf.

| Metric | Score |
|---|---|
| name accuracy | 1.0 |
| email accuracy | 1.0 |
| experience count accuracy | 1.0 |
| experience recall | 1.0 |
| start year accuracy | 0.9929 |
| education recall | 1.0 |
| skills precision | 0.9564 |
| skills recall | 0.9955 |
| skills f1 | 0.9742 |
| p50 latency ms | 2.1 |
| failures | 0 |

## 2. Job-description requirement extraction

30 synthetic job descriptions with required / nice-to-have sections in 3 phrasings.

| Metric | Score |
|---|---|
| skills precision | 0.8321 |
| skills recall | 1.0 |
| skills f1 | 0.9076 |
| importance accuracy | 1.0 |
| years range accuracy | 1.0 |
| salary accuracy | 1.0 |
| work mode accuracy | 1.0 |
| failures | 0 |

## 3. Ranking benchmark

30 jobs × 60 candidates; graded relevance 0–3 from a recruiter-style rubric (role family, required-skill coverage, seniority gap, candidate dealbreakers). 208 pairs are relevant (≥2).

### Company → candidate (rank candidates per job)

| Method | NDCG@10 | MRR | P@5 |
|---|---|---|---|
| keyword_jaccard | 0.9156 | 0.9417 | 0.86 |
| embedding_only | 0.8615 | 0.9028 | 0.8467 |
| skills_only | 0.9158 | 0.95 | 0.8533 |
| **engine_rank_v1** | 0.9634 | 1.0 | 0.8533 |

### Candidate → job (rank jobs per candidate)

| Method | NDCG@10 | MRR | P@5 |
|---|---|---|---|
| keyword_jaccard | 0.9595 | 0.9874 | 0.7849 |
| embedding_only | 0.8762 | 0.923 | 0.7358 |
| skills_only | 0.9546 | 0.978 | 0.7849 |
| **engine_rank_v1** | 0.9142 | 0.9583 | 0.7283 |

LLM rerank ablation not run (offline provider). Run with `--provider openai`.

## 4. Explanation faithfulness

100.00% of 1800 explanations name only skills that exist in the job's requirements or the candidate's profile, list matched skills the candidate really has, and never list a candidate's existing skill as missing.

## 5. Agent safety

Covered by `backend/tests/test_assistant.py`: write tools only create pending actions; invalid arguments and out-of-scope tools are rejected and fed back to the model; actions cannot be confirmed by another user, twice, or after expiry; conversations are private per user and per company.

## Caveats

- Datasets are synthetic and generated from templates, so the offline parser sees familiar layouts; real resumes are messier. Treat parsing scores as an upper bound for the offline parser and a regression signal.
- Ranking relevance labels come from a rubric that, like the engine, values skill coverage, so the engine has a structural advantage over the baselines. The comparison is most useful for ablations and regressions.
- The semantic component uses the offline hashing embedding here. Re-run with `--provider openai` (and an API key) to evaluate the LLM parsing and extraction paths.
