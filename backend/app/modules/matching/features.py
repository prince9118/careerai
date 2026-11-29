"""Load matching features in batches (row-level security decides what is visible)."""

import uuid
from collections import defaultdict
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings import LOCAL_MODEL
from app.core.enums import JobStatus
from app.modules.candidates.models import (
    CandidateCompanyBlock,
    CandidateExperience,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
)
from app.modules.companies.models import Company
from app.modules.jobs.models import Job, JobSkill
from app.modules.matching.engine import CandidateFeatures, JobFeatures, JobRequirement, SkillRef
from app.modules.matching.models import CandidateEmbedding, JobEmbedding, JobInteraction
from app.modules.skills.models import Skill


def _f(v: object) -> float | None:
    return float(v) if v is not None else None  # type: ignore[arg-type]


# ------------------------------------------------------------------ text for embeddings


def candidate_texts(
    profile: CandidateProfile,
    titles: list[str],
    descriptions: list[str],
    skills: list[str],
    desired: list[str],
) -> tuple[str, str]:
    """PII-free text: no name, contact details, links or employer names."""
    parts = [
        profile.headline or "",
        " ".join(desired),
        " ".join(titles),
        "Skills: " + ", ".join(skills),
        profile.summary or "",
        " ".join(d[:400] for d in descriptions[:4]),
    ]
    return "\n".join(p for p in parts if p).strip(), " | ".join(desired + titles[:3]) or (
        profile.headline or ""
    )


def job_texts(job: Job, required: list[str], preferred: list[str]) -> tuple[str, str]:
    parts = [
        job.title,
        job.seniority.value if job.seniority else "",
        "Required: " + ", ".join(required),
        "Preferred: " + ", ".join(preferred),
        job.description_md[:3000],
    ]
    return "\n".join(p for p in parts if p).strip(), job.title


# ------------------------------------------------------------------ candidates


async def load_candidates(
    db: AsyncSession, candidate_ids: Iterable[uuid.UUID], *, own: bool = False
) -> dict[uuid.UUID, CandidateFeatures]:
    """`own=True` additionally loads the candidate's private blocks and dismissals."""
    ids = list(dict.fromkeys(candidate_ids))
    if not ids:
        return {}
    profiles = {
        p.id: p
        for p in (
            await db.scalars(select(CandidateProfile).where(CandidateProfile.id.in_(ids)))
        ).all()
    }
    skill_rows = (
        await db.execute(
            select(
                CandidateSkill.candidate_id,
                CandidateSkill.years,
                Skill.id,
                Skill.name,
                Skill.parent_id,
            )
            .join(Skill, Skill.id == CandidateSkill.skill_id)
            .where(CandidateSkill.candidate_id.in_(profiles))
        )
    ).all()
    skills: dict[uuid.UUID, dict[int, tuple[SkillRef, float | None]]] = defaultdict(dict)
    for cid, years, sid, name, parent in skill_rows:
        skills[cid][sid] = (SkillRef(sid, name, parent), _f(years))

    prefs = {
        p.candidate_id: p
        for p in (
            await db.scalars(
                select(CandidatePreferences).where(CandidatePreferences.candidate_id.in_(profiles))
            )
        ).all()
    }
    titles: dict[uuid.UUID, list[str]] = defaultdict(list)
    for cid, title in (
        await db.execute(
            select(CandidateExperience.candidate_id, CandidateExperience.title)
            .where(CandidateExperience.candidate_id.in_(profiles))
            .order_by(CandidateExperience.is_current.desc(), CandidateExperience.start_date.desc())
        )
    ).all():
        if len(titles[cid]) < 3:
            titles[cid].append(title)
    vecs: dict[tuple[uuid.UUID, str], CandidateEmbedding] = {
        (e.candidate_id, e.kind): e
        for e in (
            await db.scalars(
                select(CandidateEmbedding).where(CandidateEmbedding.candidate_id.in_(profiles))
            )
        ).all()
    }
    blocks: dict[uuid.UUID, set[str]] = defaultdict(set)
    dismissed: dict[uuid.UUID, set[str]] = defaultdict(set)
    if own:
        for cid, company_id in (
            await db.execute(
                select(CandidateCompanyBlock.candidate_id, CandidateCompanyBlock.company_id).where(
                    CandidateCompanyBlock.candidate_id.in_(profiles)
                )
            )
        ).all():
            blocks[cid].add(str(company_id))
        for cid, job_id in (
            await db.execute(
                select(JobInteraction.candidate_id, JobInteraction.job_id).where(
                    JobInteraction.candidate_id.in_(profiles), JobInteraction.kind == "dismiss"
                )
            )
        ).all():
            dismissed[cid].add(str(job_id))

    out: dict[uuid.UUID, CandidateFeatures] = {}
    for cid, p in profiles.items():
        pr = prefs.get(cid)
        prof_vec, title_vec = vecs.get((cid, "profile")), vecs.get((cid, "titles"))
        out[cid] = CandidateFeatures(
            candidate_id=str(cid),
            skills=skills.get(cid, {}),
            total_years=float(p.total_years_experience or 0),
            seniority=p.seniority,
            desired_titles=list(pr.desired_titles or []) if pr else [],
            recent_titles=titles.get(cid, []),
            country=p.location_country,
            city=p.location_city,
            work_modes=list(pr.work_modes or []) if pr else [],
            preferred_countries=[
                str(loc["country"]) for loc in (pr.preferred_locations or []) if loc.get("country")
            ]
            if pr
            else [],
            willing_to_relocate=bool(pr and pr.willing_to_relocate),
            min_salary=pr.min_salary if pr else None,
            salary_currency=pr.salary_currency if pr else "USD",
            salary_period=pr.salary_period.value if pr else "year",
            employment_types=list(pr.employment_types or []) if pr else [],
            industries_include=list(pr.industries_include or []) if pr else [],
            industries_exclude=list(pr.industries_exclude or []) if pr else [],
            dealbreakers=list(pr.dealbreakers or []) if pr else [],
            blocked_company_ids=blocks.get(cid, set()),
            dismissed_job_ids=dismissed.get(cid, set()),
            profile_vec=list(prof_vec.embedding) if prof_vec is not None else None,
            titles_vec=list(title_vec.embedding) if title_vec is not None else None,
            embedding_model=prof_vec.model if prof_vec is not None else None,
        )
    return out


# ------------------------------------------------------------------ jobs


async def load_jobs(db: AsyncSession, job_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, JobFeatures]:
    ids = list(dict.fromkeys(job_ids))
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(Job, Company.industry)
            .join(Company, Company.id == Job.company_id)
            .where(Job.id.in_(ids))
        )
    ).all()
    reqs: dict[uuid.UUID, list[JobRequirement]] = defaultdict(list)
    for js, sid, name, parent in (
        await db.execute(
            select(JobSkill, Skill.id, Skill.name, Skill.parent_id)
            .join(Skill, Skill.id == JobSkill.skill_id)
            .where(JobSkill.job_id.in_(ids))
        )
    ).all():
        reqs[js.job_id].append(
            JobRequirement(SkillRef(sid, name, parent), js.importance.value, _f(js.min_years))
        )
    spaces: dict[uuid.UUID, dict[str, dict[str, list[float]]]] = defaultdict(dict)
    for e in (await db.scalars(select(JobEmbedding).where(JobEmbedding.job_id.in_(ids)))).all():
        spaces[e.job_id].setdefault(e.model, {})[e.kind] = list(e.embedding)
    out: dict[uuid.UUID, JobFeatures] = {}
    for job, industry in rows:
        by_model = {
            m: (v.get("profile"), v.get("titles")) for m, v in spaces.get(job.id, {}).items()
        }
        # Default vector: the provider's when present (better quality), else local.
        default = next((m for m in by_model if m != LOCAL_MODEL), None) or (
            LOCAL_MODEL if LOCAL_MODEL in by_model else None
        )
        prof, titles = by_model.get(default, (None, None)) if default else (None, None)
        out[job.id] = JobFeatures(
            job_id=str(job.id),
            company_id=str(job.company_id),
            title=job.title,
            requirements=reqs.get(job.id, []),
            company_industry=industry,
            min_years=_f(job.min_years),
            max_years=_f(job.max_years),
            seniority=job.seniority,
            work_mode=job.work_mode.value,
            country=job.location_country,
            city=job.location_city,
            salary_min=job.salary_min,
            salary_max=job.salary_max,
            salary_currency=job.salary_currency,
            salary_period=job.salary_period.value,
            employment_type=job.employment_type.value,
            published=job.status is JobStatus.published,
            profile_vec=prof,
            titles_vec=titles,
            embedding_model=default,
            vectors=by_model,
        )
    return out
