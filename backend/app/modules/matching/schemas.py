import uuid
from typing import Any

from pydantic import BaseModel, Field

from app.core.enums import JobSearchStatus, Seniority, WorkMode
from app.modules.jobs.schemas import JobCard


class MatchOut(BaseModel):
    score: float
    band: str
    direction: str
    ranking_version: str
    gated: str | None
    components: dict[str, dict[str, Any]]
    highlights: list[str]
    gaps: list[str]


class MatchSummary(BaseModel):
    score: float
    band: str
    highlights: list[str]


class Recommendation(BaseModel):
    job: JobCard
    match: MatchOut


class RecentRole(BaseModel):
    title: str
    industry: str | None
    years: float


class TalentCard(BaseModel):
    """Anonymised candidate summary: built only from structured fields, never free text,
    and without name, contact details, links, city or employer names."""

    candidate_id: uuid.UUID
    title: str | None
    seniority: Seniority | None
    total_years: float
    top_skills: list[str]
    country: str | None
    work_modes: list[str]
    job_search_status: JobSearchStatus
    recent_roles: list[RecentRole]
    access: str = "anonymous"
    match: MatchSummary | None = None


class CandidateMatch(BaseModel):
    candidate: TalentCard
    match: MatchOut


class CandidateSkillView(BaseModel):
    name: str
    years: float | None


class CandidateEducationView(BaseModel):
    degree: str | None
    field_of_study: str | None


class CandidateView(TalentCard):
    skills: list[CandidateSkillView]
    education: list[CandidateEducationView]


class TalentSearchIn(BaseModel):
    query: str | None = Field(default=None, max_length=300)
    job_id: uuid.UUID | None = None
    skills: list[str] = Field(default_factory=list, max_length=10)
    min_years: float | None = Field(default=None, ge=0, le=50)
    seniority: Seniority | None = None
    country: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$")
    work_mode: WorkMode | None = None
    limit: int = Field(default=20, ge=1, le=50)


class UnlockedJob(BaseModel):
    job_id: uuid.UUID
    title: str
    score_before: float
    score_after: float


class SkillGap(BaseModel):
    skill: str
    importance: str
    frequency: float
    jobs_unlocked: list[UnlockedJob]


class SkillGapReport(BaseModel):
    scope: str
    jobs_considered: int
    gaps: list[SkillGap]
