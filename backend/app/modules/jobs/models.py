import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps, UUIDPk
from app.core.enums import (
    EmploymentType,
    JobStatus,
    SalaryPeriod,
    Seniority,
    SkillImportance,
    WorkMode,
    str_enum,
)


class Job(UUIDPk, Timestamps, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_status_published", "status", "published_at"),
        Index("ix_jobs_company_status", "company_id", "status"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200))
    description_md: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[JobStatus] = mapped_column(
        str_enum(JobStatus, "job_status"), default=JobStatus.draft
    )
    employment_type: Mapped[EmploymentType] = mapped_column(
        str_enum(EmploymentType, "employment_type"), default=EmploymentType.full_time
    )
    work_mode: Mapped[WorkMode] = mapped_column(
        str_enum(WorkMode, "work_mode"), default=WorkMode.onsite
    )
    location_city: Mapped[str | None] = mapped_column(String(100))
    location_country: Mapped[str | None] = mapped_column(String(2))
    seniority: Mapped[Seniority | None] = mapped_column(str_enum(Seniority, "seniority"))
    min_years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    max_years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    salary_min: Mapped[int | None]
    salary_max: Mapped[int | None]
    salary_currency: Mapped[str] = mapped_column(String(3), default="USD")
    salary_period: Mapped[SalaryPeriod] = mapped_column(
        str_enum(SalaryPeriod, "salary_period"), default=SalaryPeriod.year
    )
    salary_visible: Mapped[bool] = mapped_column(Boolean, default=True)
    # AI-extracted requirements awaiting recruiter confirmation (Milestone 5).
    requirements_proposal: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    requirements_confirmed_at: Mapped[datetime | None]
    published_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]
    archived_at: Mapped[datetime | None]
    # Set for jobs imported from a company's public careers page; candidates apply there.
    source: Mapped[str | None] = mapped_column(String(40))
    source_url: Mapped[str | None] = mapped_column(String(1000))


class JobSkill(Base):
    __tablename__ = "job_skills"

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True
    )
    # Denormalised for row-level security.
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    importance: Mapped[SkillImportance] = mapped_column(
        str_enum(SkillImportance, "skill_importance"), default=SkillImportance.required
    )
    min_years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))


class SavedJob(Base):
    __tablename__ = "saved_jobs"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
