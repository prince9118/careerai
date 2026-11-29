# 3. Data and tenancy

[← Architecture index](README.md) · Table-by-table detail: [data-model.md](../data-model.md)

## Storage choices

| Data | Where | Notes |
|---|---|---|
| Relational state | PostgreSQL 16 | 34 tables, UUIDv7 primary keys (time-ordered, never sequential in URLs) |
| Vectors | pgvector `vector(1536)` columns with HNSW (cosine) indexes | `candidate_embeddings` (one model per candidate), `job_embeddings` (one row per model); two kinds each: `profile` and `titles` |
| Resume files | `resume_files` (bytea), separate from `resumes` metadata | Listing resumes never loads bytes; same RLS and backups as everything else; 5 MB cap |
| Rate-limit counters, task broker | Redis | Nothing durable lives only in Redis |

## Schema by domain

| Domain | Tables |
|---|---|
| Identity | `users`, `sessions` (refresh-token families), `user_tokens` (verify / reset), `consents` (append-only) |
| Companies | `companies`, `company_members`, `company_invitations` |
| Candidates | `candidate_profiles`, `candidate_experiences`, `candidate_educations`, `candidate_skills`, `candidate_preferences`, `candidate_company_blocks`, `resumes`, `resume_files` |
| Skills | `skills` (canonical name, aliases, parent, verified flag) |
| Jobs | `jobs`, `job_skills`, `saved_jobs` |
| Matching | `candidate_embeddings`, `job_embeddings`, `job_interactions` (dismissals), `recommendation_logs` |
| Hiring | `applications`, `application_events`, `application_notes`, `interviews`, `candidate_access_grants`, `contact_requests`, `notifications` |
| Agents | `conversations`, `messages`, `agent_memories`, `pending_actions` |
| Observability | `audit_logs` (append-only), `ai_runs` |

Notable modelling choices:

- **Applications snapshot the profile** (`profile_snapshot` JSONB) at apply time. The recruiter sees what the candidate sent, even if the profile changes later. Account deletion replaces it with a tombstone.
- **Consents are append-only.** The current state of a consent type is its latest row, so the history is the audit trail.
- **AI output is a proposal.** Parsed resumes and extracted requirements are stored as proposals (`resumes.parsed_data`, `jobs.requirements_proposal`) and merged only when the user confirms.
- **Stage history** lives in `application_events` (`from_stage`, `to_stage`, actor, reason), which feeds the funnel and time-in-stage analytics.

## Row-Level Security

RLS is enabled on every tenant-owned or person-owned table (44 policies). The API connects as `careerpilot_app`, a login role with `NOSUPERUSER NOBYPASSRLS` that does not own the tables, so policies always apply. Migrations run as the owner.

Context functions read the per-transaction settings written by the [`after_begin` hook](02-backend.md#tenant-context-in-the-database):

```sql
app_user_id()      -- current_setting('app.user_id')      as uuid, or NULL
app_company_id()   -- current_setting('app.company_id')   as uuid, or NULL
app_candidate_id() -- current_setting('app.candidate_id') as uuid, or NULL
```

Policy patterns:

| Pattern | Example |
|---|---|
| Tenant-owned | `jobs`, `applications`, `application_notes`, `interviews`: `company_id = app_company_id()` |
| Owner-only | `candidate_*`, `resumes`, `saved_jobs`, `conversations`, `messages`, `agent_memories`, `pending_actions`: the row's candidate or user is the caller |
| Public read | `jobs` and `job_embeddings` where `status = 'published'` |
| Cross-side read | Company reads of candidate rows go through `cp_company_can_view(candidate_id)` (below) |
| Token-scoped | `company_invitations` readable when `token_hash = app.invite_token_hash`, so an invitee can see the invitation they hold before joining |
| Applicant read | A candidate keeps read access to jobs they applied to, even after they close |

Table grants follow the same intent: `audit_logs` and `consents` are `SELECT, INSERT` only, and `recommendation_logs` and `ai_runs` are `INSERT` only for the app role. Nothing in the app can rewrite history.

### `SECURITY DEFINER` functions

Some decisions need data the caller must not read. These functions run as the owner, take the minimum input, and return a boolean or perform one narrow write:

| Function | Answers | Why it can't be a plain policy |
|---|---|---|
| `cp_company_can_view(cand)` | Can the current company see this candidate? True if the company holds an active access grant, **or** the candidate is discoverable, still looking, and hasn't blocked this company | Needs the candidate's private block list |
| `cp_company_has_grant(cand)` | Does the current company hold an active access grant? | Grants are candidate-owned rows |
| `cp_notify_company(company, kind, body)` | Inserts a notification for every active member | A candidate's action (apply, accept) must notify members they can't list |
| `cp_candidate_ai_ok(cand)` | Has this candidate granted `ai_processing` consent? Only answered for candidates the caller may already see or who applied to them | Companies can't read consents; company-side AI features must still honour them |

All are `STABLE` (except the notify writer), set `search_path = public`, and have `EXECUTE` revoked from `PUBLIC` and granted only to the app role.

### How a cross-tenant request fails

1. The URL has another company's application id.
2. The service queries `WHERE id = :id AND company_id = ctx.company_id`, which finds nothing.
3. Even without that filter, RLS hides the row, because `company_id <> app_company_id()`.
4. The API returns `404 not_found`. `tests/test_rls.py` checks step 3 directly by querying with filters removed.

## Migrations

Alembic, one file per milestone. Every migration grants privileges to the role from `migration_helpers.app_login_role()` and creates its own policies.

| Revision | Adds |
|---|---|
| 0001 | Identity, companies, invitations, audit log; the context functions; base grants |
| 0002 | Candidate profile, experiences, educations, skills taxonomy, preferences, privacy, blocks, resumes |
| 0003 | Jobs, job skills, saved jobs; public-read policy |
| 0004 | `ai_runs` |
| 0005 | pgvector, embeddings with HNSW indexes, job interactions, recommendation logs; `cp_company_can_view` |
| 0006 | Applications, events, notes, interviews, access grants, contact requests, notifications; grant and notify functions; resume policies for companies |
| 0007 | Conversations, messages, memories, pending actions (owner-only) |
| 0008 | `cp_candidate_ai_ok` for consent-aware company AI features |
| 0009 | `job_embeddings` keyed by `(job_id, kind, model)`, so each job can hold a local and a provider vector |
| 0010 | `ai_spend` and its two functions: the provider spend cap |
| 0011 | `jobs.source` and `jobs.source_url` for openings imported from public careers pages |

CI checks that the models and migrations match (`alembic check`).

## Deletion and retention

- **Account deletion** (candidate, password-confirmed) deletes the user. Cascades remove the profile, experience, skills, preferences, resumes and sessions. Applications are kept so company funnels stay accurate, but they are scrubbed first: the snapshot becomes a tombstone ("Deleted candidate"), the cover letter and resume link are cleared, and `candidate_id` is set to NULL by the foreign key.
- **Data export** returns the account, profile, experiences, educations, skills, preferences, consent history and resume list as JSON.
- **Company deletion** cascades to its jobs, applications, notes and members.
