# CareerPilot — API Contracts (v1)

Status: **Draft for approval** (Milestone 1). Once implemented, the authoritative spec is FastAPI's generated OpenAPI at `/api/v1/openapi.json`. This document is the design contract it must satisfy.

## 1. Conventions

- Base path: `/api/v1`. JSON only, except resume upload (multipart) and agent chat (SSE).
- Auth: session cookies (see [security and privacy](architecture/04-security-and-privacy.md#authentication)). Mutating requests must send `X-CSRF-Token`.
- IDs: UUID strings. Timestamps: ISO-8601 UTC.
- **Pagination**: cursor-based. Request `?limit=20&cursor=<opaque>`. Response `{ "items": [...], "next_cursor": "..." | null }`.
- **Errors**: `application/problem+json`:
  ```json
  { "type": "about:blank", "title": "Not found", "status": 404,
    "code": "not_found", "detail": "Job not found", "request_id": "..." ,
    "errors": [ { "loc": ["body","salary_min"], "msg": "must be <= salary_max" } ] }
  ```
  Codes: `validation_error` 422, `unauthenticated` 401, `forbidden` 403, `not_found` 404, `conflict` 409, `invalid_transition` 409, `consent_required` 403, `rate_limited` 429, `ai_unavailable` 503.
- **Idempotency**: `POST` endpoints that create things (applications, contact requests, uploads) accept `Idempotency-Key`.
- **Async jobs**: they return `202` with a resource whose `status` the client polls (`GET` on the resource).
- Role column below: **A** anonymous, **C** candidate, **R** recruiter, **Ad** company admin. "R" implies Ad too.

## 2. Auth & onboarding

| Method | Path | Role | Request → Response |
|---|---|---|---|
| POST | `/auth/register` | A | `{email, password, full_name, account_type: "candidate"\|"company_member", accept_terms_version}` → `201 Me`. Sets cookies |
| POST | `/auth/login` | A | `{email, password}` → `200 Me` |
| POST | `/auth/refresh` | A (refresh cookie) | → `204`, rotated cookies |
| POST | `/auth/logout` | any | → `204`, revokes the session |
| GET | `/auth/me` | any authed | → `Me` |
| POST | `/auth/verify-email` | A | `{token}` → `204` |
| POST | `/auth/password/forgot` | A | `{email}` → `204` (always, so emails can't be enumerated) |
| POST | `/auth/password/reset` | A | `{token, new_password}` → `204` |
| GET | `/onboarding/state` | C, R | → `{account_type, steps: [{key, done}], next_step}` |

```ts
Me = { id, email, full_name, account_type, email_verified,
       candidate?: { id, onboarding_completed, visibility },
       company?: { id, name, slug, role: "admin"|"recruiter" } | null }   // null = recruiter not yet in a company
```

## 3. Candidate — profile, resume, preferences, privacy

All under `/candidates/me`. Role **C**.

| Method | Path | Request → Response |
|---|---|---|
| GET / PATCH | `/candidates/me/profile` | `CandidateProfile` / partial update |
| POST | `/candidates/me/experiences` | `ExperienceIn` → `201 Experience` |
| PATCH / DELETE | `/candidates/me/experiences/{id}` | |
| POST / PATCH / DELETE | `/candidates/me/educations[/{id}]` | |
| GET / PUT | `/candidates/me/skills` | `[{skill: string\|skill_id, years?, proficiency?}]` → normalised `[CandidateSkill]` |
| GET | `/skills?q=` | Autocomplete → `[{id, name, category}]` (any authed user) |
| GET / PUT | `/candidates/me/preferences` | `Preferences` |
| POST | `/candidates/me/preferences/extract` | `{text}` → `PreferencePatch` (proposal only; not saved) |
| GET / PUT | `/candidates/me/privacy` | `{visibility, job_search_status, share_salary_on_apply}` |
| GET / POST / DELETE | `/candidates/me/blocked-companies[/{company_id}]` | |
| GET | `/candidates/me/access-grants` | `[{company, source, granted_at}]` |
| DELETE | `/candidates/me/access-grants/{id}` | Revoke → `204` |
| GET / POST | `/candidates/me/consents` | `[{type, version, granted, at}]` / `{type, version, granted}` |
| POST | `/candidates/me/resumes` | multipart `file` (PDF/DOCX ≤ 5 MB) → `202 Resume{status:"uploaded"}`. Parsing is queued if `ai_processing` consent exists |
| GET | `/candidates/me/resumes` | `[Resume]` |
| GET | `/candidates/me/resumes/{id}` | `Resume` including `parsed_data` when `status=parsed` |
| POST | `/candidates/me/resumes/{id}/reparse` | → `202` |
| POST | `/candidates/me/resumes/{id}/apply` | `{sections: ["profile","experiences","educations","skills"], overwrite_edited: false}` → `200 CandidateProfile` |
| POST | `/candidates/me/resumes/{id}/primary` | → `204` |
| GET | `/candidates/me/resumes/{id}/file` | → `{url, expires_at}` (60 s signed URL) |
| DELETE | `/candidates/me/resumes/{id}` | → `204`, or `409` if attached to an active application (unless `?force=true`) |
| GET | `/candidates/me/export` | → `202 {export_id}`, then a download link |
| DELETE | `/candidates/me` | `{password}` → `204` |

```ts
Resume = { id, original_filename, size_bytes, is_primary, created_at,
           status: "uploaded"|"processing"|"parsed"|"failed", error?: string,
           parsed_data?: ParsedResume }
ParsedResume = { full_name?, email?, phone?, location?, headline?, summary?,
                 experiences: [{title, company_name, start_date?, end_date?, is_current, description?}],
                 educations: [{institution, degree?, field_of_study?, start_date?, end_date?}],
                 skills: [{raw: string, skill_id?: string, years?: number}],
                 confidence: {overall: number, fields: Record<string, number>} }
```

## 4. Jobs (candidate side and public)

| Method | Path | Role | Request → Response |
|---|---|---|---|
| GET | `/jobs` | A, C | `?q=&work_mode=&country=&metro=&employment_type=&seniority=&salary_min=&cursor=` → `Page<JobCard>`. `q` uses hybrid semantic + keyword search. A logged-in candidate also gets a `match` summary per card |
| GET | `/jobs/{id}` | A, C | → `JobDetail` (published, or applied-to if closed) |
| GET | `/jobs/{id}/match` | C | → `MatchExplanation` for the current candidate |
| GET | `/companies/{slug}` | A, C | → Public company profile + open jobs |
| GET | `/candidates/me/recommendations` | C | `?cursor=` → `Page<{job: JobCard, match: MatchExplanation}>` |
| POST | `/candidates/me/recommendations/{job_id}/dismiss` | C | → `204` (feedback signal) |
| GET | `/candidates/me/skill-gap` | C | `?job_id=` or `?target_title=` or neither (top recommendations) → `SkillGapReport` |
| GET | `/candidates/me/saved-jobs` | C | `Page<JobCard>` |
| PUT / DELETE | `/candidates/me/saved-jobs/{job_id}` | C | `204` |

```ts
JobCard = { id, title, company: {id, name, slug, logo_url}, work_mode, location, employment_type,
            seniority, salary?: {min, max, currency, period}, published_at,
            match?: { score: number, band: "strong"|"good"|"fair"|"weak", top_reasons: string[] } }

MatchExplanation = {
  score: number, band: string, direction: "candidate_to_job"|"company_to_candidate",
  ranking_version: string,
  components: {
    semantic:    { score, weight },
    skills:      { score, weight, matched: string[], partial: [{skill, via}], missing_required: string[], missing_preferred: string[] },
    experience:  { score, weight, candidate_years, required_min?, required_max? },
    role:        { score, weight, reason },
    location:    { score, weight, reason },
    preferences: { score, weight, details: [{name, fit: "match"|"partial"|"mismatch"|"unknown", reason}] }
  },
  highlights: string[], gaps: string[],
  summary: string | null            // optional LLM paraphrase, grounded only in this object
}

SkillGapReport = { scope, gaps: [{ skill, importance: "required"|"preferred", frequency, jobs_unlocked: [{job_id, title, score_before, score_after}] }] }
```

| GET | `/candidates/me/recommendations/set-aside` | C | Jobs left out by a dealbreaker: `[Recommendation]` with `match.gated` and `match.gated_reason` |

## 5. Candidate — applications & contact requests

| Method | Path | Role | Request → Response |
|---|---|---|---|
| POST | `/applications` | C | `{job_id, resume_id, cover_letter?}` → `201 CandidateApplication`. Creates the access grant. `409` if already applied |
| GET | `/candidates/me/applications` | C | `?status=&cursor=` → `Page<CandidateApplication>` |
| GET | `/candidates/me/applications/{id}` | C | → `CandidateApplication` with a coarse timeline |
| POST | `/candidates/me/applications/{id}/withdraw` | C | `{revoke_access: bool}` → `200` |
| GET | `/candidates/me/contact-requests` | C | `Page<ContactRequest>` |
| POST | `/candidates/me/contact-requests/{id}/accept` \| `/decline` | C | → `200` (accept creates a grant) |

```ts
CandidateApplication = { id, job: JobCard, status: "submitted"|"in_review"|"interviewing"|"offer"|"hired"|"not_selected"|"withdrawn",
                         applied_at, updated_at, upcoming_interviews: [{round, kind, scheduled_at}],
                         timeline: [{status, at}] }       // internal stages, notes and reasons are never included
```

## 6. Company — profile, members

Company context comes from membership. Roles **R** / **Ad**.

| Method | Path | Role | Request → Response |
|---|---|---|---|
| POST | `/companies` | company_member with no company | `{name, website?, industry, size_range, hq_city?, hq_country}` → `201 Company`. Caller becomes admin |
| GET | `/company/profile` | R | `Company` |
| PATCH | `/company/profile` | Ad | partial `Company` |
| POST | `/company/profile/logo` | Ad | multipart → `{logo_url}` |
| GET | `/company/members` | R | `[{user_id, full_name, email, role, joined_at}]` |
| PATCH | `/company/members/{user_id}` | Ad | `{role}` → `200`. `409` from the last-admin guard |
| DELETE | `/company/members/{user_id}` | Ad | `204` |
| GET / POST | `/company/invitations` | Ad | `[Invitation]` / `{email, role}` → `201` (email sent) |
| DELETE | `/company/invitations/{id}` | Ad | revoke → `204` |
| GET | `/invitations/{token}` | A | → `{company_name, role, email}` (preview) |
| POST | `/invitations/{token}/accept` | company_member | → `200 Me` |

## 7. Company — jobs

| Method | Path | Role | Request → Response |
|---|---|---|---|
| GET | `/company/jobs` | R | `?status=&q=&cursor=` → `Page<CompanyJobCard>` (includes application counts per stage) |
| POST | `/company/jobs` | R | `JobIn` → `201 CompanyJob{status:"draft"}` |
| GET / PATCH | `/company/jobs/{id}` | R | `CompanyJob` / partial `JobIn` |
| DELETE | `/company/jobs/{id}` | Ad | drafts only → `204` |
| POST | `/company/jobs/generate-description` | R | `{title, brief, seniority?, work_mode?, tone?}` → **SSE** stream of Markdown, ending with `{description_md}` |
| POST | `/company/jobs/{id}/extract-requirements` | R | → `202`. When done, `CompanyJob.requirements_proposal` is set (`status` polled) |
| PUT | `/company/jobs/{id}/requirements` | R | `{skills: [{skill, importance, min_years?}], min_years?, max_years?, seniority, work_mode, location, salary?}` → `200` and `requirements_confirmed_at` is set |
| POST | `/company/jobs/{id}/publish` | R | → `200`. `409 requirements_unconfirmed` if requirements aren't confirmed yet |
| POST | `/company/jobs/{id}/close` | R | → `200` |
| POST | `/company/jobs/{id}/reopen` | R | closed → published |
| POST | `/company/jobs/{id}/archive` | Ad | → `200` |

## 8. Company — talent discovery & candidates

| Method | Path | Role | Request → Response |
|---|---|---|---|
| POST | `/company/talent/search` | R | `{query?, job_id?, filters: {skills?, min_years?, seniority?, country?, metro?, work_mode?}, cursor?}` → `Page<TalentCard>` (eligible candidates only) |
| GET | `/company/jobs/{id}/recommended-candidates` | R | `?include=applicants\|sourced\|all&cursor=` → `Page<{candidate: TalentCard, match: MatchExplanation, application_id?}>` |
| GET | `/company/candidates/{id}` | R | → `CandidateView` (tier depends on the access grant; audited) |
| GET | `/company/candidates/{id}/resume` | R | `?application_id=` → `{url, expires_at}`. `403 access_required` without a grant. Audited |
| POST | `/company/candidates/{id}/contact-requests` | R | `{job_id, message}` → `201`. `409` if one is already pending |
| POST | `/company/candidates/compare` | R | `{candidate_ids: [≤5], job_id}` → side-by-side `MatchExplanation`s |

```ts
TalentCard = { candidate_id, headline, seniority, total_years, top_skills: string[],
               location: {country, metro?}, work_modes: string[], job_search_status,
               recent_roles: [{title, industry?, company_size?, years}],          // no employer names
               access: "anonymous"|"full", match?: {score, band, top_reasons} }

CandidateView = TalentCard & {
  access: "anonymous"|"full",
  // present only when access == "full":
  full_name?, email?, phone?, links?, location_city?,
  experiences?: Experience[], educations?: Education[], skills?: CandidateSkill[],
  salary_expectation?: {...} | null,
  applications_to_this_company?: [{application_id, job_id, job_title, stage}],
  resumes_available?: [{id, label, attached_to_application_id?}] }
```

## 9. Company — applications, pipeline, interviews

| Method | Path | Role | Request → Response |
|---|---|---|---|
| GET | `/company/applications` | R | `?job_id=&stage=&q=&sort=match\|recent&cursor=` → `Page<CompanyApplication>` |
| GET | `/company/applications/{id}` | R | → `CompanyApplication` with timeline, notes and interviews |
| POST | `/company/applications/{id}/transition` | R | `{to_stage, reason_code?, reason_text?, notify_candidate: true}` → `200`. `409 invalid_transition` |
| POST | `/company/applications/bulk-transition` | R | `{application_ids: [≤100], to_stage, reason_code?}` → `{succeeded: [], failed: [{id, code}]}` |
| GET / POST | `/company/applications/{id}/notes` | R | `[Note]` / `{body}` |
| POST | `/company/applications/{id}/interviews` | R | `InterviewIn` → `201 Interview` |
| PATCH | `/company/interviews/{id}` | R | `{scheduled_at?, status?, outcome?, feedback?}` |
| GET | `/company/interviews` | R | `?from=&to=&job_id=` → upcoming interviews |

```ts
CompanyApplication = { id, job: {id, title}, candidate: CandidateView, stage, source,
                       match_score, match_explanation: MatchExplanation, applied_at, stage_changed_at,
                       timeline?: [{from_stage, to_stage, actor: {type, name?}, reason?, at}],
                       notes?: Note[], interviews?: Interview[] }
```

## 10. Company — analytics & audit

| Method | Path | Role | Request → Response |
|---|---|---|---|
| GET | `/company/analytics/overview` | R | `?from=&to=` → `{open_jobs, total_applications, hires, avg_time_to_hire_days, applications_by_week: [...]}` |
| GET | `/company/analytics/funnel` | R | `?job_id=&from=&to=` → `{stages: [{stage, count, conversion_from_prev, median_days_in_stage}], rejection_reasons: [{code, count}], sources: {applied, sourced}}` |
| GET | `/company/analytics/jobs` | R | → per-job table: views, applications, shortlisted, interviewing, offers, hires |
| GET | `/company/audit-logs` | Ad | `?actor_id=&action=&target_type=&from=&to=&cursor=` → `Page<AuditEntry>` |

## 11. Assistant (both agents)

The agent type comes from the account: candidates get the career agent and company members get the recruiter agent.

| Method | Path | Request → Response |
|---|---|---|
| POST | `/assistant/conversations` | `{title?}` → `201 Conversation` |
| GET | `/assistant/conversations` | `Page<Conversation>` |
| GET | `/assistant/conversations/{id}/messages` | `Page<Message>` (excludes raw tool payloads) |
| DELETE | `/assistant/conversations/{id}` | `204` |
| POST | `/assistant/conversations/{id}/messages` | `{content}` → **`text/event-stream`** |
| POST | `/assistant/actions/{id}/confirm` | → `200 {status:"confirmed", result}`. `409` if expired or already handled |
| POST | `/assistant/actions/{id}/cancel` | → `200` |
| GET | `/assistant/memories` | `[{id, content, created_at}]` |
| DELETE | `/assistant/memories/{id}` | `204` |

SSE events:

```
event: message.delta      data: {"text": "Here are three roles..."}
event: tool.started       data: {"tool": "search_jobs", "label": "Searching jobs"}
event: tool.completed     data: {"tool": "search_jobs", "summary": "Found 12 jobs", "cards": [JobCard...]}
event: action.proposed    data: {"action_id": "...", "tool": "apply_to_job", "preview": {"title": "Apply to Senior Backend Engineer at Acme", "details": ["Resume: resume_2026.pdf", "Shares: full profile with Acme"]}, "expires_at": "..."}
event: message.completed  data: {"message_id": "...", "usage": {"input_tokens": 0, "output_tokens": 0}}
event: error              data: {"code": "rate_limited", "detail": "..."}
```

## 11a. AI tools (explanations, writing, reranking)

All are `POST` (they spend tokens and write an `ai_runs` row), share the per-user `ai` rate-limit tier, and return `provider` (`openai`, or `offline` when the template version was used).

| Method | Path | Role | Request → Response |
|---|---|---|---|
| POST | `/candidates/me/jobs/{job_id}/match-explanation` | C | → `{summary, strengths[], concerns[], score, band, provider}` |
| POST | `/candidates/me/jobs/{job_id}/draft` | C | `{kind: application_note \| cover_letter}` → `{kind, text, warnings[], provider}` |
| POST | `/candidates/me/jobs/{job_id}/resume-tailoring` | C | → `{suggestions[{section, suggestion, reason}], emphasize_skills[], gaps_to_address[], provider}` |
| POST | `/company/jobs/{job_id}/candidates/{candidate_id}/match-explanation` | R | as the candidate version, written for a recruiter |
| POST | `/company/applications/{id}/ai-brief` | R | → `{summary, strengths[], concerns[], provider}` |
| POST | `/company/applications/{id}/interview-questions` | R | → `{questions[{question, purpose, skill, kind}], provider}` |
| POST | `/company/candidates/{candidate_id}/outreach-draft` | R | `{job_id}` → `{message, provider}` |

Reranking is a flag on the existing endpoints: `GET /candidates/me/recommendations?rerank=true` and `GET /company/jobs/{id}/recommended-candidates?rerank=true`. Reranked matches carry `rerank: {score, reason, engine_score}` and `ranking_version: "rank-v1+rerank-v1"`.

## 12. Notifications & health

| Method | Path | Role | |
|---|---|---|---|
| GET | `/notifications` | any authed | `?unread=true&cursor=` |
| POST | `/notifications/read` | any authed | `{ids}` or `{all: true}` |
| GET | `/health` | A | liveness |
| GET | `/ready` | A | DB + Redis + storage checks |
