# CareerPilot — Permissions, Tenancy & Privacy

Status: **Draft for approval** (Milestone 1).

## 1. Actors

| Actor | How identified | Scope |
|---|---|---|
| Anonymous | No session | Landing page, published job listings and job detail (no match scores), register, login |
| Candidate | `account_type=candidate` | Their own data only, plus published jobs |
| Recruiter | `account_type=company_member`, active membership `role=recruiter` | Their company's data, plus candidate data their company has been granted |
| Company admin | Active membership `role=admin` | Everything a recruiter can do, plus company settings, members and the audit log |
| Platform admin | `account_type=platform_admin` | Internal ops only (seeding, suspending abusive accounts). **No access to candidate PII through the product API** |
| Agent | Runs as the user who owns the conversation | Exactly the permissions of that user. Write actions require confirmation |

## 2. Permission map

Permissions are named strings checked in the service layer: `require(ctx, "job:publish")`. The role → permission map is a single constant in code and is unit-tested.

| Permission | Candidate | Recruiter | Admin |
|---|:-:|:-:|:-:|
| `profile:manage_own`, `resume:manage_own`, `preferences:manage_own`, `privacy:manage_own` | ✓ | | |
| `jobs:browse`, `jobs:save`, `recommendations:view_own`, `application:create`, `application:withdraw_own` | ✓ | | |
| `contact_request:respond` | ✓ | | |
| `assistant:career` | ✓ | | |
| `company:view` | | ✓ | ✓ |
| `company:update` | | | ✓ |
| `member:invite`, `member:update_role`, `member:remove` | | | ✓ |
| `job:create`, `job:update`, `job:publish`, `job:close` | | ✓ | ✓ |
| `job:archive`, `job:delete_draft` | | | ✓ |
| `job:ai_generate`, `job:ai_extract` | | ✓ | ✓ |
| `talent:search`, `talent:recommendations` | | ✓ | ✓ |
| `candidate:view_card` (anonymised) | | ✓ | ✓ |
| `candidate:view_full`, `resume:view` (**requires an access grant**, §4) | | ✓ | ✓ |
| `contact_request:send` | | ✓ | ✓ |
| `application:view`, `application:transition`, `application:note`, `interview:manage` | | ✓ | ✓ |
| `application:reopen` | | | ✓ |
| `analytics:view` | | ✓ | ✓ |
| `audit:view` | | | ✓ |
| `assistant:recruiter` | | ✓ | ✓ |

Membership is loaded from the database on every request, so a role change or removal takes effect immediately.

## 3. Resource-level rules

A permission alone is never enough. Every service call also checks the specific resource:

| Resource | Rule |
|---|---|
| Company-owned rows (jobs, applications, notes, interviews, contact requests, grants, audit logs) | `row.company_id == ctx.company_id`. On mismatch → **404** |
| Candidate-owned rows | `row.candidate_id == ctx.candidate_id`. Otherwise → 404 |
| Jobs, from the candidate side | Only `status = published`. Closed jobs are visible only to candidates who applied |
| Candidate data, from the company side | Tiered by the access rules in §4 |
| Pending agent actions | `action.user_id == ctx.user_id`, not expired, status `pending` |
| Invitations | Accepting requires the logged-in email to match the invited email. Tokens are single-use |

## 4. Candidate privacy model

### 4.1 Visibility settings (candidate-controlled)

- `visibility = private` (default): the candidate is invisible to talent search and company-side recommendations. Companies see them only after they apply.
- `visibility = discoverable`: appears in talent search and recommendations as an **anonymised card**. Turning this on requires a `discoverability` consent record.
- `job_search_status = not_looking` removes the candidate from discovery even when they are discoverable.
- **Blocked companies** never see the candidate anywhere, including their current employer if the candidate blocks it.

### 4.2 Access tiers (what a company sees)

| Data | No relationship | Anonymised card (discoverable) | Full profile (access grant) | Candidate (owner) |
|---|:-:|:-:|:-:|:-:|
| Existence of the candidate | ✗ | ✓ | ✓ | ✓ |
| Headline, skills, total years, seniority, work-mode preferences | ✗ | ✓ | ✓ | ✓ |
| Location | ✗ | Country / metro only | City | ✓ |
| Experience | ✗ | Titles + durations + **employer industry/size only** | Full, with employer names | ✓ |
| Name, email, phone, links | ✗ | ✗ | ✓ | ✓ |
| Resume file | ✗ | ✗ | ✓ (audited) | ✓ |
| Salary expectation | ✗ | Only a "within your range" boolean | Only if `share_salary_on_apply` | ✓ |
| Applications to other companies | ✗ | ✗ | ✗ | ✓ |
| Agent conversations and memories | ✗ | ✗ | ✗ | ✓ |
| Company's notes about the candidate | ✗ | — | Same company only | ✗ |

Cards use the candidate's opaque id. Card text is generated from structured fields, never from free-text summaries, which might contain a name.

### 4.3 Access grants

A company gets `candidate:view_full` for a candidate **only** through a row in `candidate_access_grants`. Rows are created when:

1. The candidate **applies** to any of the company's jobs (`source=application`), or
2. The candidate **accepts a contact request** from the company (`source=contact_request`).

Rules:
- A grant covers the company, not the individual recruiter. Every view is still audited per recruiter.
- The candidate can **revoke** a grant from settings. After revocation the company keeps the `profile_snapshot` and the resume version attached to the application (the materials the candidate actually submitted), but loses the live profile and other resumes.
- Withdrawing an application doesn't revoke the grant automatically. The withdraw dialog offers to revoke it.
- Account deletion tombstones all grants (see the data model §3).

### 4.4 Consent

Recorded with a version in `consents`:
- `terms` and `privacy`: required at registration.
- `ai_processing`: required before a resume is parsed, profile embeddings are generated, or the assistant is used. The consent text states that resume content is sent to OpenAI for processing. Without it, the candidate can still fill in the profile by hand and browse jobs, but gets keyword-only search and no AI features.
- **AI features over candidate data follow the candidate's `ai_processing` consent, whoever asks.** Match explanations, reranking, application briefs, interview questions and outreach drafts send candidate data to the provider only if that candidate consented. Otherwise the deterministic template version is returned. Companies can't read consents under RLS, so `cp_candidate_ai_ok(candidate)` (`SECURITY DEFINER`) answers with a boolean, and only for a candidate the caller can already see or who applied to them.
- **Data minimisation in AI prompts:** writing prompts drop email, phone, links and city. Recruiter-side prompts also drop the candidate's name. Rerank prompts carry structured features only (no name, employer or free text), and company-direction rerank never includes salary expectations.
- **Faithfulness gate:** any AI output that names a taxonomy skill absent from its input is discarded and logged as `rejected` in `ai_runs`. Candidate drafts additionally flag job skills the candidate does not list.
- `discoverability`: required to set `visibility=discoverable`. Withdrawing it sets visibility back to private.

## 5. Tenant isolation

Isolation is enforced in three independent layers:

1. **Routing**: company endpoints take `company_id` from the caller's membership (`/company/...`), never from the URL or body.
2. **Repository**: every repository method on a 🏢 table requires a `TenantContext` argument and adds `WHERE company_id = :ctx`. Calling one without a context fails a lint check (a custom ruff rule or an architecture test).
3. **PostgreSQL RLS** on 🏢 tables. The API connects as `cp_app`, which is not the table owner and has `NOBYPASSRLS`. Each transaction runs `SET LOCAL app.company_id` / `app.user_id` / `app.candidate_id`. Example policies:
   - `jobs`: `company_id = current_setting('app.company_id', true)::uuid OR status = 'published'`
   - `applications`: `company_id = current_setting('app.company_id', true)::uuid OR candidate_id = current_setting('app.candidate_id', true)::uuid`
   - `application_notes`, `audit_logs`, `company_invitations`: `company_id = current_setting('app.company_id', true)::uuid` only.

   Celery workers connect as `cp_worker`. That role bypasses RLS, but worker tasks only take entity ids and never serve data to users.

**Tests**: the security suite enumerates every company-scoped route and asserts 404 for a user from another company, 403 for the wrong role or for a candidate, and 401 for anonymous callers. A separate set of tests runs repository queries with the application filter removed and asserts that RLS still returns zero rows.

## 6. Sensitive actions

| Action | Who | Extra safeguards |
|---|---|---|
| View a full candidate profile | Recruiter / admin with a grant | Audit `candidate.profile_viewed` (debounced to once per hour per user and candidate) |
| Download or view a resume | Recruiter / admin with a grant | 60 s pre-signed URL; audit `candidate.resume_accessed` every time |
| Move an application stage, reject, hire | Recruiter / admin | State machine; audit; candidate notified of coarse status changes |
| Bulk reject | Recruiter / admin | Confirmation dialog with the count; one audit entry per application |
| Invite / remove a member, change a role | Admin | Audit; last-admin guard |
| Archive a job | Admin | Audit |
| Agent write action | The owning user | `pending_action` + explicit confirm; audit with `actor_type=agent` |
| Apply to a job (candidate) | Candidate | Confirmation step showing exactly what will be shared |
| Delete account | Candidate | Re-enter password; irreversible-action warning |

## 7. Audit events

`member.invited`, `member.joined`, `member.role_changed`, `member.removed`, `company.updated`, `job.created`, `job.published`, `job.closed`, `job.archived`, `talent.searched` (query + filters, no results stored), `candidate.card_viewed` (sampled), `candidate.profile_viewed`, `candidate.resume_accessed`, `contact_request.sent`, `application.stage_changed`, `application.note_added`, `interview.scheduled`, `interview.updated`, `agent.action_confirmed`.

Admins can view the log at `/company/settings` → Audit log, filterable by actor, action and date.

## 8. Rate limits (Redis sliding window)

| Tier | Limit | Key |
|---|---|---|
| `auth` (login, register, password reset) | 5/min, 20/hour | IP + email |
| `api` default | 120/min | user |
| `search` (semantic search, talent search) | 30/min | user |
| `ai` (parse, extract, generate, agent message) | 10/min, 100/day | user |
| LLM token budget | 200k tokens/day per candidate, 1M per company (configurable) | user / company |
| Uploads | 10 resumes/day | user |

Exceeding a limit returns `429` with `Retry-After` and a problem+json body with `code=rate_limited`.
