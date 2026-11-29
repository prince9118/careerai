import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.enums import JobStatus, SkillImportance
from app.core.errors import AppError, conflict, not_found
from app.core.ids import uuid7
from app.core.pagination import decode_cursor, encode_cursor
from app.modules.audit import service as audit
from app.modules.companies.models import Company
from app.modules.identity.models import User
from app.modules.jobs.models import Job, JobSkill, SavedJob
from app.modules.jobs.schemas import (
    CompanyJobOut,
    CompanyRef,
    JobCard,
    JobDetail,
    JobIn,
    JobSkillOut,
    JobUpdate,
    RequirementIn,
    Salary,
)
from app.modules.skills import service as skills
from app.modules.skills.models import Skill

MIN_DESCRIPTION_CHARS = 50
TRANSITION_EVENTS = {"publish": "job.published", "close": "job.closed", "archive": "job.archived"}


def _now() -> datetime:
    return datetime.now(UTC)


def _f(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None


def _dec(v: float | None) -> Decimal | None:
    return Decimal(str(v)) if v is not None else None


async def requirements_for(
    db: AsyncSession, job_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[JobSkillOut]]:
    if not job_ids:
        return {}
    rows = await db.execute(
        select(JobSkill, Skill.name)
        .join(Skill, Skill.id == JobSkill.skill_id)
        .where(JobSkill.job_id.in_(job_ids))
        .order_by(JobSkill.importance, Skill.name)
    )
    out: dict[uuid.UUID, list[JobSkillOut]] = defaultdict(list)
    for js, name in rows.all():
        out[js.job_id].append(
            JobSkillOut(
                skill_id=js.skill_id,
                name=name,
                importance=js.importance,
                min_years=_f(js.min_years),
            )
        )
    return out


# ------------------------------------------------------------------ company side


async def _company_job(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID, lock: bool = False
) -> Job:
    stmt = select(Job).where(Job.id == job_id, Job.company_id == ctx.company_id)
    if lock:
        stmt = stmt.with_for_update()
    job = await db.scalar(stmt)
    if job is None:
        raise not_found("Job")
    return job


async def company_job_out(db: AsyncSession, job: Job, application_count: int = 0) -> CompanyJobOut:
    reqs = (await requirements_for(db, [job.id])).get(job.id, [])
    creator = await db.get(User, job.created_by) if job.created_by else None
    return CompanyJobOut(
        id=job.id,
        title=job.title,
        status=job.status,
        description_md=job.description_md,
        employment_type=job.employment_type,
        work_mode=job.work_mode,
        location_city=job.location_city,
        location_country=job.location_country,
        seniority=job.seniority,
        min_years=_f(job.min_years),
        max_years=_f(job.max_years),
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        salary_period=job.salary_period,
        salary_visible=job.salary_visible,
        requirements=reqs,
        requirements_proposal=job.requirements_proposal,
        requirements_confirmed_at=job.requirements_confirmed_at,
        published_at=job.published_at,
        closed_at=job.closed_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
        created_by_name=creator.full_name if creator else None,
        application_count=application_count,
    )


async def list_company_jobs(
    db: AsyncSession, ctx: RequestContext, status: JobStatus | None, q: str | None
) -> list[Job]:
    stmt = select(Job).where(Job.company_id == ctx.company_id)
    if status:
        stmt = stmt.where(Job.status == status)
    else:
        stmt = stmt.where(Job.status != JobStatus.archived)
    if q:
        stmt = stmt.where(Job.title.ilike(f"%{q}%"))
    return list((await db.scalars(stmt.order_by(Job.updated_at.desc()).limit(200))).all())


async def create_job(db: AsyncSession, ctx: RequestContext, data: JobIn) -> Job:
    values: dict[str, Any] = data.model_dump()
    values["min_years"], values["max_years"] = _dec(data.min_years), _dec(data.max_years)
    job = Job(id=uuid7(), company_id=ctx.company_id, created_by=ctx.user_id, **values)
    db.add(job)
    await audit.record(
        db, ctx, "job.created", target_type="job", target_id=job.id, metadata={"title": job.title}
    )
    await db.commit()
    await db.refresh(job)
    return job


async def update_job(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID, data: JobUpdate
) -> Job:
    job = await _company_job(db, ctx, job_id, lock=True)
    if job.status is JobStatus.archived:
        raise conflict("job_archived", "Archived jobs cannot be edited")
    values = data.model_dump(exclude_unset=True)
    if "title" in values and not values["title"]:
        raise AppError(422, "validation_error", "Title cannot be empty")
    for key in ("min_years", "max_years"):
        if key in values:
            values[key] = _dec(values[key])
    for k, v in values.items():
        setattr(job, k, v)
    if (
        job.min_years is not None and job.max_years is not None and job.min_years > job.max_years
    ) or (
        job.salary_min is not None
        and job.salary_max is not None
        and job.salary_min > job.salary_max
    ):
        raise AppError(422, "validation_error", "Minimum must not exceed maximum")
    await audit.record(
        db,
        ctx,
        "job.updated",
        target_type="job",
        target_id=job.id,
        metadata={"fields": sorted(values)},
    )
    await db.commit()
    await db.refresh(job)
    return job


async def set_requirements(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID, items: list[RequirementIn]
) -> Job:
    job = await _company_job(db, ctx, job_id, lock=True)
    if job.status is JobStatus.archived:
        raise conflict("job_archived", "Archived jobs cannot be edited")
    if not any(i.importance is SkillImportance.required for i in items):
        raise AppError(422, "required_skill_missing", "Add at least one required skill")
    resolved = await skills.resolve(db, [i.name for i in items])
    by_skill: dict[int, RequirementIn] = {}
    for item in items:
        skill = resolved.get(skills.clean(item.name))
        if skill is not None:
            by_skill[skill.id] = item
    await db.execute(delete(JobSkill).where(JobSkill.job_id == job.id))
    for skill_id, item in by_skill.items():
        db.add(
            JobSkill(
                job_id=job.id,
                skill_id=skill_id,
                company_id=job.company_id,
                importance=item.importance,
                min_years=_dec(item.min_years),
            )
        )
    job.requirements_confirmed_at = _now()
    job.requirements_proposal = None
    await audit.record(
        db,
        ctx,
        "job.requirements_confirmed",
        target_type="job",
        target_id=job.id,
        metadata={"skills": len(by_skill)},
    )
    await db.commit()
    await db.refresh(job)
    return job


async def transition(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID, action: str) -> Job:
    job = await _company_job(db, ctx, job_id, lock=True)
    now = _now()
    if action == "publish":
        if job.status not in (JobStatus.draft, JobStatus.closed):
            raise conflict("invalid_transition", f"A {job.status.value} job cannot be published")
        if job.requirements_confirmed_at is None:
            raise conflict(
                "requirements_unconfirmed", "Confirm the job's skill requirements before publishing"
            )
        if len(job.description_md.strip()) < MIN_DESCRIPTION_CHARS:
            raise conflict(
                "description_required",
                f"Write a description of at least {MIN_DESCRIPTION_CHARS} characters",
            )
        job.status, job.published_at, job.closed_at = (
            JobStatus.published,
            job.published_at or now,
            None,
        )
    elif action == "close":
        if job.status is not JobStatus.published:
            raise conflict("invalid_transition", "Only published jobs can be closed")
        job.status, job.closed_at = JobStatus.closed, now
    elif action == "archive":
        if job.status is JobStatus.archived:
            raise conflict("invalid_transition", "Job is already archived")
        job.status, job.archived_at = JobStatus.archived, now
    else:  # pragma: no cover - router only passes known actions
        raise ValueError(action)
    await audit.record(
        db,
        ctx,
        TRANSITION_EVENTS[action],
        target_type="job",
        target_id=job.id,
        metadata={"title": job.title},
    )
    await db.commit()
    await db.refresh(job)
    return job


async def delete_draft(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID) -> None:
    job = await _company_job(db, ctx, job_id, lock=True)
    if job.status is not JobStatus.draft:
        raise conflict("not_a_draft", "Only drafts can be deleted; archive published jobs instead")
    await audit.record(
        db, ctx, "job.deleted", target_type="job", target_id=job.id, metadata={"title": job.title}
    )
    await db.delete(job)
    await db.commit()


# ------------------------------------------------------------------ public / candidate side


def _salary(job: Job) -> Salary | None:
    if not job.salary_visible or (job.salary_min is None and job.salary_max is None):
        return None
    return Salary(
        min=job.salary_min,
        max=job.salary_max,
        currency=job.salary_currency,
        period=job.salary_period,
    )


async def _cards(
    db: AsyncSession, rows: Sequence[tuple[Job, Company]], candidate_id: uuid.UUID | None
) -> list[JobCard]:
    ids = [j.id for j, _ in rows]
    reqs = await requirements_for(db, ids)
    saved: set[uuid.UUID] = set()
    if candidate_id and ids:
        saved = set(
            (
                await db.scalars(
                    select(SavedJob.job_id).where(
                        SavedJob.candidate_id == candidate_id, SavedJob.job_id.in_(ids)
                    )
                )
            ).all()
        )
    return [
        JobCard(
            id=j.id,
            title=j.title,
            company=CompanyRef(
                name=c.name,
                slug=c.slug,
                industry=c.industry,
                size_range=c.size_range.value if c.size_range else None,
            ),
            work_mode=j.work_mode,
            employment_type=j.employment_type,
            location_city=j.location_city,
            location_country=j.location_country,
            seniority=j.seniority,
            salary=_salary(j),
            skills=[r.name for r in reqs.get(j.id, []) if r.importance is SkillImportance.required][
                :6
            ],
            published_at=j.published_at,
            saved=j.id in saved,
            source=j.source,
            source_url=j.source_url,
        )
        for j, c in rows
    ]


async def search_public(
    db: AsyncSession,
    *,
    candidate_id: uuid.UUID | None,
    q: str | None,
    work_mode: str | None,
    country: str | None,
    employment_type: str | None,
    seniority: str | None,
    company_slug: str | None = None,
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[JobCard], str | None]:
    stmt = (
        select(Job, Company)
        .join(Company, Company.id == Job.company_id)
        .where(Job.status == JobStatus.published)
    )
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Job.title.ilike(like), Job.description_md.ilike(like), Company.name.ilike(like))
        )
    if work_mode:
        stmt = stmt.where(Job.work_mode == work_mode)
    if country:
        stmt = stmt.where(func.upper(Job.location_country) == country.upper())
    if employment_type:
        stmt = stmt.where(Job.employment_type == employment_type)
    if seniority:
        stmt = stmt.where(Job.seniority == seniority)
    if company_slug:
        stmt = stmt.where(Company.slug == company_slug)
    if (c := decode_cursor(cursor)) is not None:
        ts, jid = datetime.fromisoformat(c["p"]), uuid.UUID(c["id"])
        stmt = stmt.where(or_(Job.published_at < ts, (Job.published_at == ts) & (Job.id < jid)))
    rows = list(
        (
            await db.execute(stmt.order_by(Job.published_at.desc(), Job.id.desc()).limit(limit + 1))
        ).all()
    )
    cards = await _cards(db, rows[:limit], candidate_id)
    nxt = None
    if len(rows) > limit:
        last = rows[limit - 1][0]
        assert last.published_at is not None
        nxt = encode_cursor({"p": last.published_at.isoformat(), "id": str(last.id)})
    return cards, nxt


async def public_job(
    db: AsyncSession, job_id: uuid.UUID, candidate_id: uuid.UUID | None
) -> JobDetail:
    row = (
        await db.execute(
            select(Job, Company)
            .join(Company, Company.id == Job.company_id)
            .where(Job.id == job_id, Job.status == JobStatus.published)
        )
    ).first()
    if row is None:
        raise not_found("Job")
    job, company = row
    (card,) = await _cards(db, [row], candidate_id)
    return JobDetail(
        **card.model_dump(),
        description_md=job.description_md,
        min_years=_f(job.min_years),
        max_years=_f(job.max_years),
        requirements=(await requirements_for(db, [job.id])).get(job.id, []),
        company_description=company.description,
    )


async def save_job(db: AsyncSession, candidate_id: uuid.UUID, job_id: uuid.UUID) -> None:
    exists = await db.scalar(
        select(Job.id).where(Job.id == job_id, Job.status == JobStatus.published)
    )
    if exists is None:
        raise not_found("Job")
    if await db.get(SavedJob, (candidate_id, job_id)) is None:
        db.add(SavedJob(candidate_id=candidate_id, job_id=job_id))
        await db.commit()


async def unsave_job(db: AsyncSession, candidate_id: uuid.UUID, job_id: uuid.UUID) -> None:
    await db.execute(
        delete(SavedJob).where(SavedJob.candidate_id == candidate_id, SavedJob.job_id == job_id)
    )
    await db.commit()


async def saved_jobs(db: AsyncSession, candidate_id: uuid.UUID) -> list[JobCard]:
    rows = list(
        (
            await db.execute(
                select(Job, Company)
                .join(SavedJob, SavedJob.job_id == Job.id)
                .join(Company, Company.id == Job.company_id)
                .where(SavedJob.candidate_id == candidate_id, Job.status == JobStatus.published)
                .order_by(SavedJob.created_at.desc())
            )
        ).all()
    )
    return await _cards(db, rows, candidate_id)


async def cards_for(
    db: AsyncSession, job_ids: list[uuid.UUID], candidate_id: uuid.UUID | None
) -> list[JobCard]:
    """Published job cards in the given order."""
    if not job_ids:
        return []
    rows = (
        await db.execute(
            select(Job, Company)
            .join(Company, Company.id == Job.company_id)
            .where(Job.id.in_(job_ids), Job.status == JobStatus.published)
        )
    ).all()
    by_id = {j.id: (j, c) for j, c in rows}
    ordered = [by_id[i] for i in job_ids if i in by_id]
    return await _cards(db, ordered, candidate_id)


async def hybrid_search(
    db: AsyncSession, q: str, *, candidate_id: uuid.UUID | None, filters: dict[str, Any], limit: int
) -> list[JobCard]:
    """Semantic (embedding) + keyword search over published jobs, blended into one ranking."""
    from app.modules.matching.embedding import embed
    from app.modules.matching.engine import DEFAULT_SEMANTIC_RANGE, SEMANTIC_RANGE
    from app.modules.matching.models import JobEmbedding

    def filtered(stmt: Any) -> Any:
        stmt = stmt.where(Job.status == JobStatus.published)
        for col, value in (
            (Job.work_mode, filters.get("work_mode")),
            (Job.employment_type, filters.get("employment_type")),
            (Job.seniority, filters.get("seniority")),
        ):
            if value:
                stmt = stmt.where(col == value)
        if filters.get("country"):
            stmt = stmt.where(func.upper(Job.location_country) == filters["country"].upper())
        if filters.get("company_slug"):
            stmt = stmt.where(
                Job.company_id.in_(
                    select(Company.id).where(Company.slug == filters["company_slug"])
                )
            )
        return stmt

    (vec,), model = await embed(db, [q])
    lo, hi = SEMANTIC_RANGE.get(model, DEFAULT_SEMANTIC_RANGE)
    semantic: dict[uuid.UUID, float] = {}
    for jid, dist in (
        await db.execute(
            filtered(
                select(JobEmbedding.job_id, JobEmbedding.embedding.cosine_distance(vec))
                .join(Job, Job.id == JobEmbedding.job_id)
                .where(JobEmbedding.kind == "profile", JobEmbedding.model == model)
            )
            .order_by(JobEmbedding.embedding.cosine_distance(vec))
            .limit(50)
        )
    ).all():
        semantic[jid] = max(0.0, min(1.0, (1 - float(dist) - lo) / (hi - lo)))
    like = f"%{q.strip()}%"
    keyword: dict[uuid.UUID, float] = {}
    for jid, title_hit in (
        await db.execute(
            filtered(
                select(Job.id, Job.title.ilike(like))
                .join(Company, Company.id == Job.company_id)
                .where(
                    or_(
                        Job.title.ilike(like),
                        Job.description_md.ilike(like),
                        Company.name.ilike(like),
                    )
                )
            ).limit(50)
        )
    ).all():
        keyword[jid] = 1.0 if title_hit else 0.6
    blended = {
        jid: 0.6 * semantic.get(jid, 0.0) + 0.4 * keyword.get(jid, 0.0)
        for jid in {*semantic, *keyword}
    }
    # Pure semantic hits must clear a bar so unrelated jobs don't pad the results.
    ranked = [
        jid
        for jid, s in sorted(blended.items(), key=lambda kv: -kv[1])
        if jid in keyword or s >= 0.25
    ]
    return await cards_for(db, ranked[:limit], candidate_id)
