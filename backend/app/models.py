"""Import every model so Base.metadata is complete (used by Alembic and tests)."""

from app.core.db import Base
from app.modules.audit.models import AuditLog
from app.modules.candidates.models import CandidateProfile
from app.modules.companies.models import Company, CompanyInvitation, CompanyMember
from app.modules.identity.models import AuthSession, Consent, User, UserToken

__all__ = [
    "AuditLog",
    "AuthSession",
    "Base",
    "CandidateProfile",
    "Company",
    "CompanyInvitation",
    "CompanyMember",
    "Consent",
    "User",
    "UserToken",
]
