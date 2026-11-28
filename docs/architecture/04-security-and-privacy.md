# 4. Security and privacy

[← Architecture index](README.md) · Full permission map: [permissions.md](../permissions.md)

## Authentication

Authentication is built in, with no third-party identity provider.

| Element | Implementation |
|---|---|
| Passwords | Argon2id |
| Access token | JWT, 15 minutes, claims `sub` (user) and `sid` (session) only. Cookie `cp_access` |
| Refresh token | Opaque `sid.secret`, 30 days, stored hashed in `sessions`, rotates on every use. Cookie `cp_refresh` |
| Cookies | `HttpOnly`, `Secure` in production, `SameSite=Lax`, path `/`, first-party through the Next.js rewrite |
| CSRF | Double submit: readable cookie `cp_csrf`, which must be echoed in `X-CSRF-Token` on every unsafe method |
| Email tokens | Verification (24 h) and reset tokens are single-use and stored hashed |

### Refresh rotation and reuse detection

```mermaid
sequenceDiagram
    participant P as proxy.ts / browser
    participant API
    participant DB as sessions

    P->>API: POST /auth/refresh (cp_refresh = sid.secret)
    API->>DB: lock session sid, compare hash
    alt active and unexpired
        API->>DB: revoke sid, create sid2 in the same family
        API-->>P: new cp_access + cp_refresh + cp_csrf
    else already rotated, within 20 s and the family has a live session
        API-->>P: treated as a benign race between two tabs
    else already rotated otherwise
        API->>DB: revoke every session in the family
        API-->>P: 401 refresh_reused (possible token theft)
    end
```

Every authenticated request re-checks the session row, so logout, family revocation or an expired session ends access immediately, not when the JWT expires.

## Authorization in three layers

1. **Permission map** (`app/core/permissions.py`): one map from `(account type, company role)` to a set of `Permission` values. Candidates, recruiters and admins get fixed sets, and admin = recruiter + admin-only permissions (company update, member management, archive and delete jobs, reopen rejected applications). Endpoints declare what they need with `require_company(P.x)`.
2. **Resource rules in services:** tenant ownership via `ctx.company_id`, candidate access grants, state-machine rules (who may move an application where), last-admin protection, and invitation validity.
3. **PostgreSQL RLS:** the database refuses rows outside the caller's context, even if layers 1–2 miss something. See [data and tenancy](03-data-and-tenancy.md#row-level-security).

`tests/test_security_matrix.py` enumerates **every** `/company/*` route from the app's router and checks it as anonymous (401), a candidate (403), a company account with no company (403), the wrong role (403), another tenant (404) and the allowed role (success). A new company route without a matrix entry fails the suite.

## Candidate privacy model

| Tier | Who sees it | What they see |
|---|---|---|
| Private | Nobody (default) | Not in talent search or company recommendations |
| Discoverable (anonymous card) | Companies, when the candidate is discoverable, still looking, and hasn't blocked them | Title, seniority, years, top skills, country, work modes, recent roles (title, industry, years). **No** name, contact details, links, city, employer names or free text |
| Full profile | A company holding an **access grant** | Name, contact details, experience with employers, education, resume |

Access grants are created when the candidate **applies** (to that company) or **accepts a contact request**, and the candidate can revoke them in Settings. Applications keep their snapshot after revocation, because that is what the candidate submitted. Blocking a company hides the candidate from it entirely. These rules live in `cp_company_can_view` and `cp_company_has_grant`, so they hold for every query, including agent tools.

Every company view of a full profile and every resume download is audited (`candidate.profile_viewed`, `candidate.resume_accessed`).

## Consent

Consents are versioned, append-only rows:

| Consent | Effect |
|---|---|
| `terms`, `privacy` | Required at registration |
| `discoverability` | Required to become discoverable; withdrawing it makes the profile private |
| `ai_processing` | Allows the candidate's data to reach the model provider. Without it, every AI feature that touches their data runs on its offline version |

**AI consent follows the data, not the requester.** When a recruiter asks for an application brief, interview questions, an outreach draft, an explanation or a rerank, the candidate's consent decides whether a model may see that candidate's data. `cp_candidate_ai_ok(candidate)` answers this for company contexts without exposing the consent table. See [AI layer](05-ai-layer.md#consent-and-data-minimisation).

## Untrusted input

- Resume text, job descriptions, candidate notes and chat input go to models inside delimited `<document type="…">` blocks, with a system rule that their content is data, never instructions.
- Scores come from the deterministic engine, so a "rank me first" line in a resume can't change a score. Rerank blending caps the model's influence at 40% and ignores ids the model invents.
- Resume uploads are limited to 5 MB. The type is sniffed from the bytes (PDF/DOCX only), not the filename or `Content-Type`. Downloads are served with `X-Content-Type-Options: nosniff` and `Content-Disposition: attachment`.
- Markdown (job descriptions) is rendered without raw HTML.

## Audit log

`audit_logs` is append-only (the app role has `SELECT, INSERT` only). It records the actor, action, target, company and client IP / user agent:

- Company: `company.created`, `company.updated`
- Members: `member.invited`, `member.invitation_revoked`, `member.joined`, `member.role_changed`, `member.removed`
- Jobs: `job.created`, `job.updated`, `job.published`, `job.closed`, `job.archived`, `job.deleted`, `job.requirements_confirmed`
- Applications: `application.received`, `application.stage_changed`, `application.status_changed`, `application.note_added`, `application.withdrawn`
- Candidate data access: `candidate.profile_viewed`, `candidate.resume_accessed`

Actions confirmed from an agent's pending action are recorded with `actor_type = agent`. Admins can browse the log in Company → Settings.

## Other controls

- **Rate limits** per tier, including a daily AI budget per user (see [backend](02-backend.md#rate-limiting)).
- **Security headers:** `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store` on API responses.
- **Request ids** on every response (`X-Request-ID`) and in every error body.
- **No sequential ids**: UUIDv7 everywhere.
- **404 instead of 403** for resources in another tenant.
- **Secrets** come from the environment (`CP_JWT_SECRET` must be at least 32 characters in production); `.env` is gitignored.
