import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps, UUIDPk
from app.core.enums import (
    CandidateVisibility,
    DataSource,
    JobSearchStatus,
    Proficiency,
    ResumeStatus,
    SalaryPeriod,
    Seniority,
    str_enum,
)


class CandidateProfile(UUIDPk, Timestamps, Base):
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

    headline: Mapped[str | None] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(40))
    links: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    location_city: Mapped[str | None] = mapped_column(String(100))
    location_country: Mapped[str | None] = mapped_column(String(2))
    seniority: Mapped[Seniority | None] = mapped_column(str_enum(Seniority, "seniority"))
    # Derived from experiences (overlaps merged); recomputed on every change.
    total_years_experience: Mapped[Decimal] = mapped_column(Numeric(4, 1), default=Decimal(0))
    completeness: Mapped[int] = mapped_column(SmallInteger, default=0)
    share_salary_on_apply: Mapped[bool] = mapped_column(Boolean, default=False)


class CandidateExperience(UUIDPk, Timestamps, Base):
    __tablename__ = "candidate_experiences"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    company_name: Mapped[str] = mapped_column(String(200))
    company_industry: Mapped[str | None] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(150))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str | None] = mapped_column(Text)
    source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "data_source"), default=DataSource.manual
    )


class CandidateEducation(UUIDPk, Timestamps, Base):
    __tablename__ = "candidate_educations"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    institution: Mapped[str] = mapped_column(String(200))
    degree: Mapped[str | None] = mapped_column(String(150))
    field_of_study: Mapped[str | None] = mapped_column(String(150))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "data_source"), default=DataSource.manual
    )


class CandidateSkill(Base):
    __tablename__ = "candidate_skills"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True
    )
    years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    proficiency: Mapped[Proficiency | None] = mapped_column(str_enum(Proficiency, "proficiency"))
    source: Mapped[DataSource] = mapped_column(
        str_enum(DataSource, "data_source"), default=DataSource.manual
    )


class CandidatePreferences(Timestamps, Base):
    __tablename__ = "candidate_preferences"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    desired_titles: Mapped[list[str]] = mapped_column(ARRAY(String(150)), default=list)
    work_modes: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list)
    # [{"city": "...", "country": "US"}]
    preferred_locations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    willing_to_relocate: Mapped[bool] = mapped_column(Boolean, default=False)
    min_salary: Mapped[int | None]
    salary_currency: Mapped[str] = mapped_column(String(3), default="USD")
    salary_period: Mapped[SalaryPeriod] = mapped_column(
        str_enum(SalaryPeriod, "salary_period"), default=SalaryPeriod.year
    )
    employment_types: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list)
    industries_include: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    industries_exclude: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    # Names of preferences above that are hard constraints, e.g. {"work_modes", "min_salary"}.
    dealbreakers: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)


class CandidateCompanyBlock(Base):
    __tablename__ = "candidate_company_blocks"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Resume(UUIDPk, Base):
    __tablename__ = "resumes"
    __table_args__ = (
        Index(
            "uq_resumes_one_primary",
            "candidate_id",
            unique=True,
            postgresql_where=text("is_primary AND deleted_at IS NULL"),
        ),
    )

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[ResumeStatus] = mapped_column(
        str_enum(ResumeStatus, "resume_status"), default=ResumeStatus.uploaded
    )
    extracted_text: Mapped[str | None] = mapped_column(Text)
    parsed_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    parse_error: Mapped[str | None] = mapped_column(String(500))
    applied_to_profile_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ResumeFile(Base):
    """File bytes, kept apart from metadata so listing resumes never loads them.

    Stored in Postgres so the app runs on hosts without persistent disks; the storage
    interface (app.modules.candidates.storage) allows swapping in S3 later.
    """

    __tablename__ = "resume_files"

    resume_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"), primary_key=True
    )
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True
    )
    data: Mapped[bytes] = mapped_column(LargeBinary)
