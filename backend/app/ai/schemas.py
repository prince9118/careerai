"""Structured outputs produced by the AI layer. Every field is optional or defaulted so a
model can omit what it does not find instead of inventing it."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.enums import EmploymentType, Seniority, SkillImportance, WorkMode


def _iso_or_none(v: object) -> object:
    """Accept 'YYYY', 'YYYY-MM' or full dates; anything else becomes None."""
    if v in (None, "", "null"):
        return None
    if isinstance(v, str):
        s = v.strip()
        if len(s) == 4 and s.isdigit():
            return f"{s}-01-01"
        if len(s) == 7 and s[4] == "-":
            return f"{s}-01"
    return v


class ParsedExperience(BaseModel):
    title: str = Field(max_length=200)
    company_name: str = Field(max_length=200)
    location: str | None = Field(default=None, max_length=150)
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool = False
    description: str | None = Field(default=None, max_length=5000)

    _dates = field_validator("start_date", "end_date", mode="before")(_iso_or_none)


class ParsedEducation(BaseModel):
    institution: str = Field(max_length=200)
    degree: str | None = Field(default=None, max_length=150)
    field_of_study: str | None = Field(default=None, max_length=150)
    start_date: date | None = None
    end_date: date | None = None

    _dates = field_validator("start_date", "end_date", mode="before")(_iso_or_none)


class ParsedSkill(BaseModel):
    name: str = Field(max_length=100)
    years: float | None = Field(default=None, ge=0, le=50)


class ParsedResume(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    location_city: str | None = Field(default=None, max_length=100)
    location_country: str | None = Field(default=None, max_length=2)
    headline: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=5000)
    links: list[str] = Field(default_factory=list, max_length=10)
    experiences: list[ParsedExperience] = Field(default_factory=list, max_length=30)
    educations: list[ParsedEducation] = Field(default_factory=list, max_length=10)
    skills: list[ParsedSkill] = Field(default_factory=list, max_length=80)
    seniority: Seniority | None = None


class ExtractedRequirement(BaseModel):
    name: str = Field(max_length=100)
    importance: SkillImportance = SkillImportance.required
    min_years: float | None = Field(default=None, ge=0, le=50)


class JobRequirementsProposal(BaseModel):
    skills: list[ExtractedRequirement] = Field(default_factory=list, max_length=40)
    seniority: Seniority | None = None
    min_years: float | None = Field(default=None, ge=0, le=50)
    max_years: float | None = Field(default=None, ge=0, le=50)
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    location_city: str | None = Field(default=None, max_length=100)
    location_country: str | None = Field(default=None, max_length=2)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, max_length=3)


class PreferencePatch(BaseModel):
    desired_titles: list[str] | None = None
    work_modes: list[WorkMode] | None = None
    preferred_locations: list[dict[str, str | None]] | None = None
    willing_to_relocate: bool | None = None
    min_salary: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, max_length=3)
    employment_types: list[EmploymentType] | None = None
    industries_include: list[str] | None = None
    industries_exclude: list[str] | None = None
    dealbreakers: (
        list[
            Literal[
                "work_modes",
                "min_salary",
                "employment_types",
                "industries_exclude",
                "preferred_locations",
            ]
        ]
        | None
    ) = None
