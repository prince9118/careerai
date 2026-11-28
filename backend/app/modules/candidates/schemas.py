import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.core.enums import (
    CandidateVisibility,
    ConsentType,
    DataSource,
    EmploymentType,
    JobSearchStatus,
    Proficiency,
    ResumeStatus,
    SalaryPeriod,
    Seniority,
    WorkMode,
)


def _upper(v: str) -> str:
    return v.upper()


def _strip(v: str) -> str:
    return v.strip()


CountryCode = Annotated[str, Field(pattern=r"^[A-Za-z]{2}$"), AfterValidator(_upper)]
Short = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_strip)]
LongText = Annotated[str, Field(max_length=5000)]


class Link(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    url: HttpUrl


# ------------------------------------------------------------------ profile


class ProfileUpdate(BaseModel):
    full_name: Short | None = None
    headline: str | None = Field(default=None, max_length=200)
    summary: LongText | None = None
    phone: str | None = Field(default=None, max_length=40, pattern=r"^[0-9+()\-.\s]*$")
    links: list[Link] | None = Field(default=None, max_length=8)
    location_city: str | None = Field(default=None, max_length=100)
    location_country: CountryCode | None = None
    seniority: Seniority | None = None


class ProfileOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    headline: str | None
    summary: str | None
    phone: str | None
    links: list[Link]
    location_city: str | None
    location_country: str | None
    seniority: Seniority | None
    total_years_experience: float
    completeness: int
    completeness_missing: list[str]
    visibility: CandidateVisibility
    job_search_status: JobSearchStatus
    share_salary_on_apply: bool
    onboarding_completed: bool


# ------------------------------------------------------------------ experience & education


class ExperienceIn(BaseModel):
    title: Short
    company_name: Short
    company_industry: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=150)
    start_date: date
    end_date: date | None = None
    is_current: bool = False
    description: LongText | None = None

    @model_validator(mode="after")
    def _dates(self) -> "ExperienceIn":
        if self.is_current:
            self.end_date = None
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if self.start_date > date.today():
            raise ValueError("start_date cannot be in the future")
        return self


class ExperienceOut(ExperienceIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: DataSource


class EducationIn(BaseModel):
    institution: Short
    degree: str | None = Field(default=None, max_length=150)
    field_of_study: str | None = Field(default=None, max_length=150)
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _dates(self) -> "EducationIn":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class EducationOut(EducationIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: DataSource


# ------------------------------------------------------------------ skills


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    years: float | None = Field(default=None, ge=0, le=50)
    proficiency: Proficiency | None = None


class CandidateSkillOut(BaseModel):
    skill_id: int
    name: str
    category: str
    years: float | None
    proficiency: Proficiency | None
    source: DataSource
    is_verified: bool


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str


# ------------------------------------------------------------------ preferences


class LocationPref(BaseModel):
    city: str | None = Field(default=None, max_length=100)
    country: CountryCode


DEALBREAKER_FIELDS = Literal[
    "work_modes", "min_salary", "employment_types", "industries_exclude", "preferred_locations"
]


class Preferences(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    desired_titles: list[Annotated[str, Field(min_length=1, max_length=150)]] = Field(
        default_factory=list, max_length=10
    )
    work_modes: list[WorkMode] = Field(default_factory=list)
    preferred_locations: list[LocationPref] = Field(default_factory=list, max_length=10)
    willing_to_relocate: bool = False
    min_salary: int | None = Field(default=None, ge=0, le=10_000_000)
    salary_currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    salary_period: SalaryPeriod = SalaryPeriod.year
    employment_types: list[EmploymentType] = Field(default_factory=list)
    industries_include: list[Annotated[str, Field(max_length=100)]] = Field(
        default_factory=list, max_length=20
    )
    industries_exclude: list[Annotated[str, Field(max_length=100)]] = Field(
        default_factory=list, max_length=20
    )
    dealbreakers: list[DEALBREAKER_FIELDS] = Field(default_factory=list)


# ------------------------------------------------------------------ privacy & consent


class PrivacyIn(BaseModel):
    visibility: CandidateVisibility
    job_search_status: JobSearchStatus
    share_salary_on_apply: bool = False
    # Required (true) when switching to discoverable; recorded as a consent.
    discoverability_consent: bool = False


class PrivacyOut(BaseModel):
    visibility: CandidateVisibility
    job_search_status: JobSearchStatus
    share_salary_on_apply: bool


class ConsentIn(BaseModel):
    consent_type: Literal[ConsentType.ai_processing, ConsentType.discoverability]
    granted: bool


class ConsentOut(BaseModel):
    consent_type: ConsentType
    version: str
    granted: bool
    created_at: datetime


class BlockIn(BaseModel):
    company_slug: str = Field(min_length=1, max_length=80)


class BlockedCompany(BaseModel):
    company_id: uuid.UUID
    name: str
    slug: str


# ------------------------------------------------------------------ resumes


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    is_primary: bool
    status: ResumeStatus
    parse_error: str | None
    parsed_data: dict | None = None  # type: ignore[type-arg]
    applied_to_profile_at: datetime | None
    created_at: datetime


class DeleteAccountIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


ResumeSection = Literal["profile", "experiences", "educations", "skills"]


def _all_sections() -> list[ResumeSection]:
    return ["profile", "experiences", "educations", "skills"]


class ApplyResumeIn(BaseModel):
    sections: list[ResumeSection] = Field(default_factory=_all_sections, min_length=1)
    # Overwrite profile basics the candidate already filled in. Experiences, education and
    # skills are always merged (added), never replaced.
    overwrite_profile: bool = False


class ApplyResumeOut(BaseModel):
    profile_fields: list[str]
    experiences_added: int
    educations_added: int
    skills_added: int


class PreferenceTextIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
