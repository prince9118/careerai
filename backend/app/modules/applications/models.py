import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps, UUIDPk
from app.core.enums import (
    ActorType,
    ApplicationSource,
    ApplicationStage,
    ContactStatus,
    GrantSource,
    InterviewKind,
    InterviewOutcome,
    InterviewStatus,
    RejectionReason,
    str_enum,
)


class Application(UUIDPk, Timestamps, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("job_id", "candidate_id"),
        Index("ix_applications_company_stage", "company_id", "stage"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    # Nullable: deleting a candidate account tombstones applications instead of removing
    # them, so the company's funnel history stays correct without any personal data.
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="SET NULL"), index=True
    )
    resume_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("resumes.id", ondelete="SET NULL")
    )
    cover_letter: Mapped[str | None] = mapped_column(Text)
    stage: Mapped[ApplicationStage] = mapped_column(
        str_enum(ApplicationStage, "application_stage"), default=ApplicationStage.applied
    )
    source: Mapped[ApplicationSource] = mapped_column(
        str_enum(ApplicationSource, "application_source"), default=ApplicationSource.applied
    )
    # What the candidate submitted, frozen at apply time.
    profile_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    match_score: Mapped[float | None] = mapped_column(Numeric(5, 4))
    match_explanation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    rejection_reason: Mapped[RejectionReason | None] = mapped_column(
        str_enum(RejectionReason, "rejection_reason")
    )
    rejection_note: Mapped[str | None] = mapped_column(String(1000))
    stage_changed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ApplicationEvent(UUIDPk, Base):
    """Append-only stage history: drives timelines and funnel analytics."""

    __tablename__ = "application_events"
    __table_args__ = (Index("ix_application_events_company_created", "company_id", "created_at"),)

    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_type: Mapped[ActorType] = mapped_column(str_enum(ActorType, "actor_type"))
    from_stage: Mapped[ApplicationStage | None] = mapped_column(
        str_enum(ApplicationStage, "from_stage")
    )
    to_stage: Mapped[ApplicationStage] = mapped_column(str_enum(ApplicationStage, "to_stage"))
    reason: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ApplicationNote(UUIDPk, Base):
    __tablename__ = "application_notes"

    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Interview(UUIDPk, Timestamps, Base):
    __tablename__ = "interviews"

    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    round: Mapped[int] = mapped_column(SmallInteger, default=1)
    kind: Mapped[InterviewKind] = mapped_column(str_enum(InterviewKind, "interview_kind"))
    scheduled_at: Mapped[datetime]
    duration_min: Mapped[int] = mapped_column(SmallInteger, default=45)
    location_or_link: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[InterviewStatus] = mapped_column(
        str_enum(InterviewStatus, "interview_status"), default=InterviewStatus.scheduled
    )
    outcome: Mapped[InterviewOutcome] = mapped_column(
        str_enum(InterviewOutcome, "interview_outcome"), default=InterviewOutcome.pending
    )
    feedback: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class CandidateAccessGrant(UUIDPk, Base):
    """The single source of truth for whether a company may see a candidate's full profile."""

    __tablename__ = "candidate_access_grants"
    __table_args__ = (
        Index(
            "uq_access_grants_active",
            "company_id",
            "candidate_id",
            "source",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[GrantSource] = mapped_column(str_enum(GrantSource, "grant_source"))
    source_id: Mapped[uuid.UUID]
    granted_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None]


class ContactRequest(UUIDPk, Base):
    __tablename__ = "contact_requests"
    __table_args__ = (
        Index(
            "uq_contact_requests_pending",
            "company_id",
            "candidate_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    sender_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    message: Mapped[str] = mapped_column(String(2000))
    status: Mapped[ContactStatus] = mapped_column(
        str_enum(ContactStatus, "contact_status"), default=ContactStatus.pending
    )
    expires_at: Mapped[datetime]
    responded_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Notification(UUIDPk, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
