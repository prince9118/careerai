import uuid
from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps, UUIDPk
from app.core.enums import CandidateVisibility, JobSearchStatus, str_enum


class CandidateProfile(UUIDPk, Timestamps, Base):
    """Minimal in Milestone 2; profile fields arrive in Milestone 3."""

    __tablename__ = "candidate_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    visibility: Mapped[CandidateVisibility] = mapped_column(
        str_enum(CandidateVisibility, "candidate_visibility"),
        default=CandidateVisibility.private,
    )
    job_search_status: Mapped[JobSearchStatus] = mapped_column(
        str_enum(JobSearchStatus, "job_search_status"), default=JobSearchStatus.open
    )
    onboarding_completed_at: Mapped[datetime | None]
