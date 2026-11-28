import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl

from app.core.enums import CompanyRole, CompanySize
from app.modules.identity.schemas import Email


def _upper(v: str) -> str:
    return v.upper()


CountryCode = Annotated[str, Field(pattern=r"^[A-Za-z]{2}$"), AfterValidator(_upper)]


class CompanyIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    website: HttpUrl | None = None
    industry: str | None = Field(default=None, max_length=100)
    size_range: CompanySize | None = None
    hq_city: str | None = Field(default=None, max_length=100)
    hq_country: CountryCode | None = None
    description: str | None = Field(default=None, max_length=5000)


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    website: HttpUrl | None = None
    industry: str | None = Field(default=None, max_length=100)
    size_range: CompanySize | None = None
    hq_city: str | None = Field(default=None, max_length=100)
    hq_country: CountryCode | None = None
    description: str | None = Field(default=None, max_length=5000)


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    website: str | None
    industry: str | None
    size_range: CompanySize | None
    hq_city: str | None
    hq_country: str | None
    description: str | None
    created_at: datetime


class PublicCompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    slug: str
    website: str | None
    industry: str | None
    size_range: CompanySize | None
    hq_city: str | None
    hq_country: str | None
    description: str | None


class MemberOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    role: CompanyRole
    joined_at: datetime


class MemberRoleUpdate(BaseModel):
    role: CompanyRole


class InvitationIn(BaseModel):
    email: Email
    role: CompanyRole = CompanyRole.recruiter


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: CompanyRole
    expires_at: datetime
    created_at: datetime


class InvitationPreview(BaseModel):
    company_name: str
    role: CompanyRole
    email: str
