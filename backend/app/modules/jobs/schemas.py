import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.core.enums import (
    EmploymentType,
    JobStatus,
    SalaryPeriod,
    Seniority,
    SkillImportance,
    WorkMode,
)


def _upper(v: str) -> str:
    return v.upper()


CountryCode = Annotated[str, Field(pattern=r"^[A-Za-z]{2}$"), AfterValidator(_upper)]
Years = Annotated[float, Field(ge=0, le=50)]
Money = Annotated[int, Field(ge=0, le=100_000_000)]


class _JobFields(BaseModel):
    description_md: str = Field(default="", max_length=20_000)
    employment_type: EmploymentType = EmploymentType.full_time
    work_mode: WorkMode = WorkMode.onsite
    location_city: str | None = Field(default=None, max_length=100)
    location_country: CountryCode | None = None
    seniority: Seniority | None = None
    min_years: Years | None = None
    max_years: Years | None = None
    salary_min: Money | None = None
    salary_max: Money | None = None
    salary_currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    salary_period: SalaryPeriod = SalaryPeriod.year
    salary_visible: bool = True


def _check_ranges(m: "JobIn | JobUpdate") -> None:
    if m.min_years is not None and m.max_years is not None and m.min_years > m.max_years:
        raise ValueError("min_years must be <= max_years")
    if m.salary_min is not None and m.salary_max is not None and m.salary_min > m.salary_max:
        raise ValueError("salary_min must be <= salary_max")


class JobIn(_JobFields):
    title: str = Field(min_length=2, max_length=200)

    @model_validator(mode="after")
    def _ranges(self) -> "JobIn":
        _check_ranges(self)
        return self


class JobUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description_md: str | None = Field(default=None, max_length=20_000)
    employment_type: EmploymentType | None = None
    work_mode: WorkMode | None = None
    location_city: str | None = Field(default=None, max_length=100)
    location_country: CountryCode | None = None
    seniority: Seniority | None = None
    min_years: Years | None = None
    max_years: Years | None = None
    salary_min: Money | None = None
    salary_max: Money | None = None
    salary_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    salary_period: SalaryPeriod | None = None
    salary_visible: bool | None = None

    @model_validator(mode="after")
    def _ranges(self) -> "JobUpdate":
        _check_ranges(self)
        return self


class RequirementIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    importance: SkillImportance = SkillImportance.required
    min_years: Years | None = None


class RequirementsIn(BaseModel):
    skills: list[RequirementIn] = Field(max_length=40)


class JobSkillOut(BaseModel):
    skill_id: int
    name: str
    importance: SkillImportance
    min_years: float | None


class Salary(BaseModel):
    min: int | None
    max: int | None
    currency: str
    period: SalaryPeriod


class CompanyRef(BaseModel):
    name: str
    slug: str
    industry: str | None = None
    size_range: str | None = None


class JobCard(BaseModel):
    id: uuid.UUID
    title: str
    company: CompanyRef
    work_mode: WorkMode
    employment_type: EmploymentType
    location_city: str | None
    location_country: str | None
    seniority: Seniority | None
    salary: Salary | None
    skills: list[str]
    published_at: datetime | None
    saved: bool = False
    # External listing: where it came from and the page to apply on.
    source: str | None = None
    source_url: str | None = None


class JobDetail(JobCard):
    description_md: str
    min_years: float | None
    max_years: float | None
    requirements: list[JobSkillOut]
    company_description: str | None


class CompanyJobOut(BaseModel):
    id: uuid.UUID
    title: str
    status: JobStatus
    description_md: str
    employment_type: EmploymentType
    work_mode: WorkMode
    location_city: str | None
    location_country: str | None
    seniority: Seniority | None
    min_years: float | None
    max_years: float | None
    salary_min: int | None
    salary_max: int | None
    salary_currency: str
    salary_period: SalaryPeriod
    salary_visible: bool
    requirements: list[JobSkillOut]
    requirements_proposal: dict | None  # type: ignore[type-arg]
    requirements_confirmed_at: datetime | None
    published_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    created_by_name: str | None
    application_count: int = 0


class GenerateDescriptionIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    brief: str = Field(default="", max_length=3000)
    seniority: Seniority | None = None
    work_mode: WorkMode | None = None
    skills: list[Annotated[str, Field(max_length=100)]] = Field(default_factory=list, max_length=20)


class GenerateDescriptionOut(BaseModel):
    description_md: str
    provider: str
