"""Role → permission map. The single source of truth for RBAC (see docs/permissions.md §2).

Permissions are necessary but not sufficient: services also check resource ownership,
tenant scope and candidate access grants.
"""

from enum import StrEnum

from app.core.enums import AccountType, CompanyRole


class Permission(StrEnum):
    # Candidate
    profile_manage_own = "profile:manage_own"
    resume_manage_own = "resume:manage_own"
    preferences_manage_own = "preferences:manage_own"
    privacy_manage_own = "privacy:manage_own"
    jobs_browse = "jobs:browse"
    jobs_save = "jobs:save"
    recommendations_view_own = "recommendations:view_own"
    application_create = "application:create"
    application_withdraw_own = "application:withdraw_own"
    contact_request_respond = "contact_request:respond"
    assistant_career = "assistant:career"
    # Company: recruiter + admin
    company_view = "company:view"
    job_create = "job:create"
    job_update = "job:update"
    job_publish = "job:publish"
    job_close = "job:close"
    job_ai_generate = "job:ai_generate"
    job_ai_extract = "job:ai_extract"
    talent_search = "talent:search"
    talent_recommendations = "talent:recommendations"
    candidate_view_card = "candidate:view_card"
    candidate_view_full = "candidate:view_full"
    resume_view = "resume:view"
    contact_request_send = "contact_request:send"
    application_view = "application:view"
    application_transition = "application:transition"
    application_note = "application:note"
    interview_manage = "interview:manage"
    analytics_view = "analytics:view"
    assistant_recruiter = "assistant:recruiter"
    # Company: admin only
    company_update = "company:update"
    member_view_invitations = "member:view_invitations"
    member_invite = "member:invite"
    member_update_role = "member:update_role"
    member_remove = "member:remove"
    job_archive = "job:archive"
    job_delete_draft = "job:delete_draft"
    application_reopen = "application:reopen"
    audit_view = "audit:view"


P = Permission

CANDIDATE_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        P.profile_manage_own,
        P.resume_manage_own,
        P.preferences_manage_own,
        P.privacy_manage_own,
        P.jobs_browse,
        P.jobs_save,
        P.recommendations_view_own,
        P.application_create,
        P.application_withdraw_own,
        P.contact_request_respond,
        P.assistant_career,
    }
)

RECRUITER_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        P.company_view,
        P.job_create,
        P.job_update,
        P.job_publish,
        P.job_close,
        P.job_ai_generate,
        P.job_ai_extract,
        P.talent_search,
        P.talent_recommendations,
        P.candidate_view_card,
        P.candidate_view_full,
        P.resume_view,
        P.contact_request_send,
        P.application_view,
        P.application_transition,
        P.application_note,
        P.interview_manage,
        P.analytics_view,
        P.assistant_recruiter,
    }
)

ADMIN_ONLY_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        P.company_update,
        P.member_view_invitations,
        P.member_invite,
        P.member_update_role,
        P.member_remove,
        P.job_archive,
        P.job_delete_draft,
        P.application_reopen,
        P.audit_view,
    }
)

ADMIN_PERMISSIONS: frozenset[Permission] = RECRUITER_PERMISSIONS | ADMIN_ONLY_PERMISSIONS


def permissions_for(
    account_type: AccountType, company_role: CompanyRole | None
) -> frozenset[Permission]:
    if account_type is AccountType.candidate:
        return CANDIDATE_PERMISSIONS
    if account_type is AccountType.company_member:
        if company_role is CompanyRole.admin:
            return ADMIN_PERMISSIONS
        if company_role is CompanyRole.recruiter:
            return RECRUITER_PERMISSIONS
        return frozenset()  # registered recruiter without a company yet
    # Platform admins get no product permissions over tenant/candidate data.
    return frozenset()
