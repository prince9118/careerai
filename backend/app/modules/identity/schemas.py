import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.core.enums import AccountType, CandidateVisibility, CompanyRole


def _normalise_email(v: str) -> str:
    return v.strip().lower()


def check_password_strength(v: str) -> str:
    if v.strip() != v:
        raise ValueError("must not start or end with whitespace")
    if len(set(v)) < 4:
        raise ValueError("is too simple")
    return v


def _strip_required(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("must not be blank")
    return v


Email = Annotated[EmailStr, AfterValidator(_normalise_email)]
NewPassword = Annotated[
    str, Field(min_length=10, max_length=128), AfterValidator(check_password_strength)
]
FullName = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_strip_required)]


class RegisterIn(BaseModel):
    email: Email
    password: NewPassword
    full_name: FullName
    account_type: Literal[AccountType.candidate, AccountType.company_member]
    accept_terms_version: str = Field(min_length=1, max_length=32)


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ForgotPasswordIn(BaseModel):
    email: Email


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: NewPassword


class MeCandidate(BaseModel):
    id: uuid.UUID
    onboarding_completed: bool
    visibility: CandidateVisibility


class MeCompany(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: CompanyRole


class Me(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    account_type: AccountType
    email_verified: bool
    candidate: MeCandidate | None = None
    company: MeCompany | None = None


class OnboardingStep(BaseModel):
    key: str
    done: bool


class OnboardingState(BaseModel):
    account_type: AccountType
    steps: list[OnboardingStep]
    next_step: str | None
