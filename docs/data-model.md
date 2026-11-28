# CareerPilot — Data Model

Status: **Draft for approval** (Milestone 1).

PostgreSQL 16 with the `pgvector` and `citext` extensions. Every primary key is a `uuid` (UUIDv7, so ids sort by time), except `audit_logs`, which uses `bigint identity`. Every table has `created_at` / `updated_at timestamptz`; they are left out below. 🏢 marks **company-scoped tables**: they carry `company_id`, and RLS applies to them.

## 1. ER diagram

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o| candidate_profiles : "is (candidate)"
    users ||--o{ company_members : "is (recruiter)"
    companies ||--o{ company_members : employs
    companies ||--o{ company_invitations : sends
    companies ||--o{ jobs : posts

    candidate_profiles ||--o{ candidate_experiences : has
    candidate_profiles ||--o{ candidate_educations : has
    candidate_profiles ||--o{ candidate_skills : has
    candidate_profiles ||--|| candidate_preferences : has
    candidate_profiles ||--o{ resumes : uploads
    candidate_profiles ||--o{ candidate_company_blocks : blocks
    candidate_profiles ||--o{ candidate_embeddings : "embedded as"
    skills ||--o{ candidate_skills : ""
    skills ||--o{ job_skills : ""
    jobs ||--o{ job_skills : requires
    jobs ||--o{ job_embeddings : "embedded as"

    jobs ||--o{ applications : receives
    candidate_profiles ||--o{ applications : submits
    resumes ||--o{ applications : "attached to"
    applications ||--o{ application_events : history
    applications ||--o{ application_notes : notes
    applications ||--o{ interviews : schedules

    candidate_profiles ||--o{ saved_jobs : saves
    jobs ||--o{ saved_jobs : ""
    candidate_profiles ||--o{ job_interactions : ""
    companies ||--o{ contact_requests : sends
    candidate_profiles ||--o{ contact_requests : receives
    companies ||--o{ candidate_access_grants : holds
    candidate_profiles ||--o{ candidate_access_grants : grants

    users ||--o{ conversations : has
    conversations ||--o{ messages : contains
    conversations ||--o{ pending_actions : proposes
    users ||--o{ agent_memories : has
    users ||--o{ consents : records
    users ||--o{ notifications : receives
    companies ||--o{ audit_logs : ""
```

## 2. Tables

### Identity

**users**: `id`, `email citext UNIQUE`, `password_hash`, `full_name`, `account_type enum(candidate, company_member, platform_admin)`, `email_verified_at`, `status enum(active, suspended, deleted)`, `last_login_at`.
The account type is fixed at registration. One person who wants both roles uses two accounts. This keeps candidate privacy and company tenancy from ever mixing on one identity.

**sessions**: `id`, `user_id`, `refresh_token_hash`, `family_id`, `expires_at`, `revoked_at`, `ip inet`, `user_agent`. Reusing a rotated token revokes the whole `family_id`.

**user_tokens**: `id`, `user_id`, `purpose enum(email_verify, password_reset)`, `token_hash`, `expires_at`, `used_at`.

**consents**: append-only. `id`, `user_id`, `consent_type enum(terms, privacy, ai_processing, discoverability)`, `version`, `granted bool`, `ip`. The current state is the latest row per type.

### Companies

**companies**: `id`, `name`, `slug UNIQUE`, `website`, `industry`, `size_range enum`, `hq_city`, `hq_country`, `description`, `logo_key`, `created_by`.

🏢 **company_members**: `id`, `company_id`, `user_id`, `role enum(admin, recruiter)`, `status enum(active, removed)`, `invited_by`, `joined_at`.
`UNIQUE(company_id, user_id)`, plus a partial unique index `(user_id) WHERE status='active'`: in v1 each user belongs to one company. A last-admin guard prevents removing or demoting the only admin.

🏢 **company_invitations**: `id`, `company_id`, `email citext`, `role`, `token_hash`, `invited_by`, `expires_at`, `accepted_at`, `revoked_at`.

### Candidates

**candidate_profiles**: `id`, `user_id UNIQUE`, `headline`, `summary`, `phone`, `links jsonb`, `location_city`, `location_country char(2)`, `location_metro`, `total_years_experience numeric(4,1)` (derived), `seniority enum(intern, junior, mid, senior, lead, principal, executive)`, `visibility enum(private, discoverable)` (default `private`), `job_search_status enum(active, open, not_looking)`, `onboarding_completed_at`, `completeness smallint`.

**candidate_experiences**: `id`, `candidate_id`, `title`, `company_name`, `company_industry`, `company_size`, `location`, `start_date`, `end_date`, `is_current`, `description`, `source enum(manual, resume)`, `user_edited bool`, `sort_order`.

**candidate_educations**: `id`, `candidate_id`, `institution`, `degree`, `field_of_study`, `start_date`, `end_date`, `source`, `user_edited`.

**candidate_skills**: PK `(candidate_id, skill_id)`, `years numeric(4,1)`, `proficiency enum(beginner, intermediate, advanced, expert)`, `last_used_year`, `source enum(manual, resume, inferred)`.

**candidate_preferences**: PK `candidate_id`, `desired_titles text[]`, `work_modes text[]` (remote/hybrid/onsite), `preferred_locations jsonb` (`[{city, country, metro}]`), `willing_to_relocate bool`, `min_salary int`, `salary_currency char(3)`, `salary_period enum(year, month, hour)`, `employment_types text[]`, `industries_include text[]`, `industries_exclude text[]`, `company_sizes text[]`, `dealbreakers text[]` (names of the preferences above that are hard constraints, e.g. `{"work_modes","min_salary"}`), `share_salary_on_apply bool`.

**candidate_company_blocks**: PK `(candidate_id, company_id)`. A blocked company never sees the candidate anywhere, in search or recommendations.

**resumes**: `id`, `candidate_id`, `storage_key` (random), `original_filename`, `mime_type`, `size_bytes`, `sha256`, `is_primary`, `status enum(uploaded, processing, parsed, failed)`, `extracted_text text`, `parsed_data jsonb` (`ParsedResume`, the proposal), `parse_run_id → ai_runs`, `parse_error`, `applied_to_profile_at`, `deleted_at`. Partial unique index: one `is_primary` per candidate.

### Skills taxonomy

**skills**: `id`, `name UNIQUE`, `slug UNIQUE`, `category`, `parent_id → skills` (nullable, for "related skill" credit), `aliases text[]` (GIN index), `embedding vector(1536)`, `is_verified bool`.

### Jobs

🏢 **jobs**: `id`, `company_id`, `created_by`, `title`, `description_md`, `status enum(draft, published, closed, archived)`, `employment_type`, `work_mode`, `location_city`, `location_country`, `location_metro`, `remote_regions text[]`, `seniority`, `min_years`, `max_years`, `salary_min`, `salary_max`, `salary_currency`, `salary_visible bool`, `requirements_proposal jsonb` (extraction output awaiting confirmation), `requirements_confirmed_at`, `published_at`, `closed_at`, `archived_at`.
Index: `(status, published_at)`, `(company_id, status)`. A job can be published only once its requirements are confirmed.

🏢 **job_skills**: PK `(job_id, skill_id)`, `importance enum(required, preferred)`, `min_years`. `company_id` is denormalised onto it for RLS.

### Embeddings

**candidate_embeddings**: PK `(candidate_id, kind)`, `kind enum(profile, titles)`, `model`, `content_hash`, `embedding vector(1536)`.
**job_embeddings**: PK `(job_id, kind)`, same columns.
Each has an HNSW index (`vector_cosine_ops`, m=16, ef_construction=64) per kind. Storing `model` and `content_hash` means a model change is a controlled re-embed job, and unchanged entities are skipped.

### Discovery and access

**saved_jobs**: PK `(candidate_id, job_id)`.

**job_interactions**: `id`, `candidate_id`, `job_id`, `type enum(view, dismiss, apply_click)`. These are feedback signals: `dismiss` is a hard gate in candidate→job matching, and the rest feed the eval.

🏢 **contact_requests**: `id`, `company_id`, `job_id`, `candidate_id`, `sender_id`, `message`, `status enum(pending, accepted, declined, expired)`, `expires_at`, `responded_at`. Limited to one pending request per (company, candidate).

🏢 **candidate_access_grants**: `id`, `company_id`, `candidate_id`, `source enum(application, contact_request)`, `source_id`, `granted_at`, `revoked_at`. **This is the single source of truth for whether company X may see candidate Y's full profile.**

**recommendation_logs**: `id`, `direction enum(candidate_to_job, company_to_candidate)`, `subject_id`, `item_id`, `company_id` (nullable), `rank`, `score`, `components jsonb`, `ranking_version`, `served_at`, `clicked_at`, `outcome`. Monthly partitions, kept for 180 days.

### Applications and pipeline

🏢 **applications**: `id`, `job_id`, `company_id` (denormalised), `candidate_id`, `resume_id`, `cover_letter`, `stage enum(applied, screening, shortlisted, interviewing, offer, hired, rejected, withdrawn)`, `source enum(applied, sourced)`, `profile_snapshot jsonb` (profile as submitted), `match_score numeric(4,3)`, `match_explanation jsonb`, `rejection_reason enum + text`, `stage_changed_at`. `UNIQUE(job_id, candidate_id)`.

🏢 **application_events**: append-only. `id`, `application_id`, `company_id`, `actor_user_id` (null = candidate or system), `actor_type enum(user, agent, candidate, system)`, `from_stage`, `to_stage`, `reason`. This table drives the timeline and the funnel analytics (stage conversion, time in stage).

🏢 **application_notes**: `id`, `application_id`, `company_id`, `author_id`, `body`. Never visible to candidates.

🏢 **interviews**: `id`, `application_id`, `company_id`, `round smallint`, `kind enum(screen, technical, onsite, final, other)`, `scheduled_at`, `duration_min`, `location_or_link`, `interviewer_user_ids uuid[]`, `status enum(scheduled, completed, cancelled, no_show)`, `outcome enum(pending, pass, fail)`, `feedback`, `created_by`.

**Stage state machine** (enforced in the service layer; every transition writes an `application_events` row and an audit entry):

```mermaid
stateDiagram-v2
    [*] --> applied
    applied --> screening
    applied --> shortlisted
    screening --> shortlisted
    shortlisted --> interviewing
    interviewing --> offer
    offer --> hired
    applied --> rejected
    screening --> rejected
    shortlisted --> rejected
    interviewing --> rejected
    offer --> rejected
    applied --> withdrawn
    screening --> withdrawn
    shortlisted --> withdrawn
    interviewing --> withdrawn
    offer --> withdrawn
    rejected --> screening : reopen (admin only)
    hired --> [*]
    rejected --> [*]
    withdrawn --> [*]
```

Only the candidate can move an application to `withdrawn`. Candidates see a coarse status: *Submitted* (applied or screening), *In review* (shortlisted), *Interviewing*, *Offer*, *Hired*, *Not selected* (rejected), *Withdrawn*. Internal stages, notes and rejection reasons stay internal.

### Assistant

**conversations**: `id`, `user_id`, `agent_type enum(career, recruiter)`, `company_id` (recruiter only; 🏢), `title`, `rolling_summary`, `summary_upto_message_id`.

**messages**: `id`, `conversation_id`, `role enum(user, assistant, tool)`, `content`, `tool_calls jsonb`, `tool_call_id`, `token_count`.

**agent_memories**: `id`, `user_id`, `agent_type`, `content`, `source_message_id`, `deleted_at`. The user can view and delete these.

**pending_actions**: `id`, `conversation_id`, `user_id`, `company_id` (nullable), `tool_name`, `arguments jsonb` (already validated), `preview jsonb`, `status enum(pending, confirmed, cancelled, expired, failed)`, `expires_at`, `executed_at`, `result jsonb`.

### Platform

**ai_runs**: `id`, `task` (e.g. `resume_parse`, `jd_extract`, `jd_generate`, `pref_extract`, `match_summary`, `agent_turn`), `subject_type`, `subject_id`, `user_id`, `company_id`, `model`, `prompt_version`, `input_hash`, `output jsonb`, `status`, `latency_ms`, `input_tokens`, `output_tokens`, `cost_usd numeric(10,6)`, `error`.

🏢 **audit_logs**: `id bigint`, `company_id`, `actor_user_id`, `actor_type enum(user, agent, system)`, `action`, `target_type`, `target_id`, `metadata jsonb`, `ip`, `user_agent`, `request_id`, `created_at`. Index `(company_id, created_at DESC)`. The app role has INSERT and SELECT only.

**notifications**: `id`, `user_id`, `type`, `payload jsonb`, `read_at`.

## 3. Deletion and retention

- **Candidate account deletion** hard-deletes the profile, experiences, skills, preferences, embeddings, memories, conversations and the resume objects in storage. In existing applications, `profile_snapshot` is replaced by a tombstone ("Deleted candidate"), so company funnel counts stay correct but no PII remains.
- **Resume deletion** removes the stored object. If the resume is attached to an active application, the candidate must withdraw the application first or confirm that the attached copy will be removed too.
- **Job archive** is a soft state. Archived jobs are hidden from candidates, and their applications are kept for analytics.
- **Data export** (`GET /candidates/me/export`) returns all of the candidate's data as JSON plus their resume files.
