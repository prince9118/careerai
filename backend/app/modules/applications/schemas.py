import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.core.enums import (
    ApplicationSource,
    ApplicationStage,
    ContactStatus,
    GrantSource,
    InterviewKind,
    InterviewOutcome,
    InterviewStatus,
    RejectionReason,
    Seniority,
)

CandidateStatus = Literal[
    "submitted", "in_review", "interviewing", "offer", "hired", "not_selected", "withdrawn"
]

COARSE: dict[ApplicationStage, CandidateStatus] = {
    ApplicationStage.applied: "submitted",
    ApplicationStage.screening: "submitted",
    ApplicationStage.shortlisted: "in_review",
    ApplicationStage.interviewing: "interviewing",
    ApplicationStage.offer: "offer",
    ApplicationStage.hired: "hired",
    ApplicationStage.rejected: "not_selected",
    ApplicationStage.withdrawn: "withdrawn",
}


class JobRef(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str
    company_slug: str
    status: str


# ------------------------------------------------------------------ candidate side


class ApplyIn(BaseModel):
    job_id: uuid.UUID
    resume_id: uuid.UUID | None = None
    cover_letter: str | None = Field(default=None, max_length=5000)


class UpcomingInterview(BaseModel):
    round: int
    kind: InterviewKind
    scheduled_at: datetime
    duration_min: int
    location_or_link: str | None


class TimelineEntry(BaseModel):
    status: CandidateStatus
    at: datetime


class CandidateApplicationOut(BaseModel):
    id: uuid.UUID
    job: JobRef
    status: CandidateStatus
    applied_at: datetime
    updated_at: datetime
    resume_filename: str | None
    upcoming_interviews: list[UpcomingInterview]
    timeline: list[TimelineEntry]


class WithdrawIn(BaseModel):
    revoke_access: bool = False


class ContactRequestOut(BaseModel):
    id: uuid.UUID
    company_name: str
    company_slug: str
    job_id: uuid.UUID | None
    job_title: str | None
    message: str
    status: ContactStatus
    created_at: datetime
    expires_at: datetime


class GrantOut(BaseModel):
    id: uuid.UUID
    company_name: str
    company_slug: str
    source: GrantSource
    granted_at: datetime


# ------------------------------------------------------------------ company side


class CandidateBrief(BaseModel):
    candidate_id: uuid.UUID | None
    full_name: str
    title: str | None
    seniority: Seniority | None
    total_years: float
    top_skills: list[str]


class CompanyApplicationOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    job_title: str
    candidate: CandidateBrief
    stage: ApplicationStage
    source: ApplicationSource
    match_score: float | None
    applied_at: datetime
    stage_changed_at: datetime


class StageEvent(BaseModel):
    from_stage: ApplicationStage | None
    to_stage: ApplicationStage
    actor_type: str
    actor_name: str | None
    reason: str | None
    at: datetime


class NoteOut(BaseModel):
    id: uuid.UUID
    body: str
    author_name: str | None
    created_at: datetime


class InterviewOut(BaseModel):
    id: uuid.UUID
    application_id: uuid.UUID
    round: int
    kind: InterviewKind
    scheduled_at: datetime
    duration_min: int
    location_or_link: str | None
    status: InterviewStatus
    outcome: InterviewOutcome
    feedback: str | None
    candidate_name: str | None = None
    job_title: str | None = None


class CompanyApplicationDetail(CompanyApplicationOut):
    cover_letter: str | None
    resume_id: uuid.UUID | None
    resume_filename: str | None
    snapshot: dict[str, Any]
    match_explanation: dict[str, Any] | None
    rejection_reason: RejectionReason | None
    rejection_note: str | None
    access_active: bool
    timeline: list[StageEvent]
    notes: list[NoteOut]
    interviews: list[InterviewOut]
    allowed_transitions: list[ApplicationStage]


class TransitionIn(BaseModel):
    to_stage: ApplicationStage
    reason_code: RejectionReason | None = None
    reason_text: str | None = Field(default=None, max_length=1000)
    notify_candidate: bool = True

    @model_validator(mode="after")
    def _reject_needs_reason(self) -> "TransitionIn":
        if self.to_stage is ApplicationStage.rejected and self.reason_code is None:
            raise ValueError("reason_code is required when rejecting")
        return self


class BulkTransitionIn(BaseModel):
    application_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    to_stage: ApplicationStage
    reason_code: RejectionReason | None = None
    reason_text: str | None = Field(default=None, max_length=1000)


class BulkFailure(BaseModel):
    id: uuid.UUID
    code: str


class BulkResult(BaseModel):
    succeeded: list[uuid.UUID]
    failed: list[BulkFailure]


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class InterviewIn(BaseModel):
    kind: InterviewKind
    scheduled_at: datetime
    duration_min: int = Field(default=45, ge=15, le=480)
    location_or_link: str | None = Field(default=None, max_length=500)
    round: int | None = Field(default=None, ge=1, le=20)


class InterviewUpdate(BaseModel):
    scheduled_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=15, le=480)
    location_or_link: str | None = Field(default=None, max_length=500)
    status: InterviewStatus | None = None
    outcome: InterviewOutcome | None = None
    feedback: str | None = Field(default=None, max_length=5000)


class ContactRequestIn(BaseModel):
    job_id: uuid.UUID | None = None
    message: str = Field(min_length=10, max_length=2000)


class CompanyContactOut(BaseModel):
    id: uuid.UUID
    candidate_id: uuid.UUID
    job_title: str | None
    message: str
    status: ContactStatus
    created_at: datetime


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    payload: dict[str, Any]
    read_at: datetime | None
    created_at: datetime


class MarkReadIn(BaseModel):
    ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    all: bool = False


# ------------------------------------------------------------------ analytics


class FunnelStage(BaseModel):
    stage: ApplicationStage
    count: int
    conversion_from_prev: float | None
    median_days_in_stage: float | None


class FunnelOut(BaseModel):
    stages: list[FunnelStage]
    rejected: int
    withdrawn: int
    rejection_reasons: dict[str, int]
    sources: dict[str, int]


class WeekCount(BaseModel):
    week_start: str
    count: int


class OverviewOut(BaseModel):
    open_jobs: int
    total_applications: int
    active_pipeline: int
    hires: int
    avg_days_to_hire: float | None
    applications_by_week: list[WeekCount]


class JobStats(BaseModel):
    job_id: uuid.UUID
    title: str
    status: str
    by_stage: dict[str, int]
    total: int
