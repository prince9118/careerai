from enum import StrEnum

from sqlalchemy import Enum as SAEnum


class AccountType(StrEnum):
    candidate = "candidate"
    company_member = "company_member"
    platform_admin = "platform_admin"


class UserStatus(StrEnum):
    active = "active"
    suspended = "suspended"
    deleted = "deleted"


class CompanyRole(StrEnum):
    admin = "admin"
    recruiter = "recruiter"


class MemberStatus(StrEnum):
    active = "active"
    removed = "removed"


class TokenPurpose(StrEnum):
    email_verify = "email_verify"
    password_reset = "password_reset"  # noqa: S105 - enum value, not a secret


class ConsentType(StrEnum):
    terms = "terms"
    privacy = "privacy"
    ai_processing = "ai_processing"
    discoverability = "discoverability"


class CandidateVisibility(StrEnum):
    private = "private"
    discoverable = "discoverable"


class JobSearchStatus(StrEnum):
    active = "active"
    open = "open"
    not_looking = "not_looking"


class CompanySize(StrEnum):
    s1_10 = "1-10"
    s11_50 = "11-50"
    s51_200 = "51-200"
    s201_500 = "201-500"
    s501_1000 = "501-1000"
    s1001_5000 = "1001-5000"
    s5000_plus = "5000+"


class ActorType(StrEnum):
    user = "user"
    agent = "agent"
    candidate = "candidate"
    system = "system"


def str_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Store enums as VARCHAR + CHECK constraint (cheap to extend in migrations)."""
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


class Seniority(StrEnum):
    intern = "intern"
    junior = "junior"
    mid = "mid"
    senior = "senior"
    lead = "lead"
    principal = "principal"
    executive = "executive"


SENIORITY_LEVEL = {s: i for i, s in enumerate(Seniority)}


class Proficiency(StrEnum):
    beginner = "beginner"
    intermediate = "intermediate"
    advanced = "advanced"
    expert = "expert"


class DataSource(StrEnum):
    manual = "manual"
    resume = "resume"
    inferred = "inferred"


class ResumeStatus(StrEnum):
    uploaded = "uploaded"
    processing = "processing"
    parsed = "parsed"
    failed = "failed"


class WorkMode(StrEnum):
    remote = "remote"
    hybrid = "hybrid"
    onsite = "onsite"


class EmploymentType(StrEnum):
    full_time = "full_time"
    part_time = "part_time"
    contract = "contract"
    internship = "internship"
    temporary = "temporary"


class SalaryPeriod(StrEnum):
    year = "year"
    month = "month"
    hour = "hour"


class JobStatus(StrEnum):
    draft = "draft"
    published = "published"
    closed = "closed"
    archived = "archived"


class SkillImportance(StrEnum):
    required = "required"
    preferred = "preferred"


class ApplicationStage(StrEnum):
    applied = "applied"
    screening = "screening"
    shortlisted = "shortlisted"
    interviewing = "interviewing"
    offer = "offer"
    hired = "hired"
    rejected = "rejected"
    withdrawn = "withdrawn"


TERMINAL_STAGES = frozenset(
    {ApplicationStage.hired, ApplicationStage.rejected, ApplicationStage.withdrawn}
)


class ApplicationSource(StrEnum):
    applied = "applied"
    sourced = "sourced"


class GrantSource(StrEnum):
    application = "application"
    contact_request = "contact_request"


class ContactStatus(StrEnum):
    pending = "pending"
    accepted = "accepted"
    declined = "declined"
    expired = "expired"


class InterviewKind(StrEnum):
    screen = "screen"
    technical = "technical"
    onsite = "onsite"
    final = "final"
    other = "other"


class InterviewStatus(StrEnum):
    scheduled = "scheduled"
    completed = "completed"
    cancelled = "cancelled"
    no_show = "no_show"


class InterviewOutcome(StrEnum):
    pending = "pending"
    passed = "pass"
    failed = "fail"


class RejectionReason(StrEnum):
    skills = "skills"
    experience = "experience"
    location = "location"
    compensation = "compensation"
    position_filled = "position_filled"
    other = "other"
