"""Import every model so Base.metadata is complete (used by Alembic and tests)."""

from app.ai.models import AIRun
from app.core.db import Base
from app.modules.audit.models import AuditLog
from app.modules.candidates.models import (
    CandidateCompanyBlock,
    CandidateEducation,
    CandidateExperience,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
    Resume,
    ResumeFile,
)
from app.modules.companies.models import Company, CompanyInvitation, CompanyMember
from app.modules.identity.models import AuthSession, Consent, User, UserToken
from app.modules.jobs.models import Job, JobSkill, SavedJob
from app.modules.matching.models import (
    CandidateEmbedding,
    JobEmbedding,
    JobInteraction,
    RecommendationLog,
)
from app.modules.skills.models import Skill

__all__ = [
    "AIRun",
    "AuditLog",
    "AuthSession",
    "Base",
    "CandidateCompanyBlock",
    "CandidateEducation",
    "CandidateEmbedding",
    "CandidateExperience",
    "CandidatePreferences",
    "CandidateProfile",
    "CandidateSkill",
    "Company",
    "CompanyInvitation",
    "CompanyMember",
    "Consent",
    "Job",
    "JobEmbedding",
    "JobInteraction",
    "JobSkill",
    "RecommendationLog",
    "Resume",
    "ResumeFile",
    "SavedJob",
    "Skill",
    "User",
    "UserToken",
]
