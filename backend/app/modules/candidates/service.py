import hashlib
import re
import uuid
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.context import RequestContext
from app.core.enums import CandidateVisibility, ConsentType, ResumeStatus
from app.core.errors import AppError, forbidden, not_found
from app.core.ids import uuid7
from app.core.security import verify_password
from app.modules.candidates.models import (
    CandidateCompanyBlock,
    CandidateEducation,
    CandidateExperience,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
    Resume,
    ResumeFile,
)
from app.modules.candidates.schemas import (
    BlockedCompany,
    CandidateSkillOut,
    ConsentOut,
    EducationIn,
    ExperienceIn,
    Preferences,
    PrivacyIn,
    ProfileOut,
    ProfileUpdate,
    SkillIn,
)
from app.modules.companies.models import Company
from app.modules.identity.models import Consent, User
from app.modules.skills import service as skills
from app.modules.skills.models import Skill

MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUMES = 10
PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _now() -> datetime:
    return datetime.now(UTC)


def _cid(ctx: RequestContext) -> uuid.UUID:
    assert ctx.candidate_id is not None
    return ctx.candidate_id


async def get_profile_row(db: AsyncSession, ctx: RequestContext) -> CandidateProfile:
    profile = await db.get(CandidateProfile, _cid(ctx))
    if profile is None:
        raise not_found("Profile")
    return profile


# ------------------------------------------------------------------ derived fields


def merged_years(periods: list[tuple[date, date | None]], today: date | None = None) -> float:
    """Total years of experience with overlapping periods counted once."""
    today = today or date.today()
    spans = sorted((s, min(e or today, today)) for s, e in periods if s <= today)
    total_days, cur_s, cur_e = 0, None, None
    for s, e in spans:
        if cur_e is None or s > cur_e:
            if cur_e is not None and cur_s is not None:
                total_days += (cur_e - cur_s).days
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_s is not None and cur_e is not None:
        total_days += (cur_e - cur_s).days
    return round(total_days / 365.25, 1)


COMPLETENESS_WEIGHTS: list[tuple[str, int]] = [
    ("headline", 15),
    ("summary", 10),
    ("location", 10),
    ("experience", 20),
    ("education", 5),
    ("skills", 15),
    ("preferences", 15),
    ("resume", 10),
]


async def recompute(db: AsyncSession, profile: CandidateProfile) -> list[str]:
    """Refresh derived fields; returns the list of missing completeness items."""
    cid = profile.id
    periods = (
        await db.execute(
            select(CandidateExperience.start_date, CandidateExperience.end_date).where(
                CandidateExperience.candidate_id == cid
            )
        )
    ).all()
    profile.total_years_experience = Decimal(str(merged_years([(s, e) for s, e in periods])))

    n_edu = await db.scalar(select(func.count()).where(CandidateEducation.candidate_id == cid))
    n_skills = await db.scalar(select(func.count()).where(CandidateSkill.candidate_id == cid))
    prefs = await db.get(CandidatePreferences, cid)
    n_resumes = await db.scalar(
        select(func.count()).where(Resume.candidate_id == cid, Resume.deleted_at.is_(None))
    )
    present = {
        "headline": bool(profile.headline),
        "summary": bool(profile.summary),
        "location": bool(profile.location_country),
        "experience": bool(periods),
        "education": bool(n_edu),
        "skills": (n_skills or 0) >= 3,
        "preferences": bool(prefs and (prefs.desired_titles or prefs.work_modes)),
        "resume": bool(n_resumes),
    }
    profile.completeness = sum(w for k, w in COMPLETENESS_WEIGHTS if present[k])
    if profile.onboarding_completed_at is None and profile.completeness >= 50:
        profile.onboarding_completed_at = _now()
    return [k for k, _ in COMPLETENESS_WEIGHTS if not present[k]]


async def profile_out(db: AsyncSession, ctx: RequestContext) -> ProfileOut:
    profile = await get_profile_row(db, ctx)
    missing = await recompute(db, profile)
    await db.commit()
    return ProfileOut(
        id=profile.id,
        full_name=ctx.user.full_name,
        email=ctx.user.email,
        headline=profile.headline,
        summary=profile.summary,
        phone=profile.phone,
        links=profile.links or [],  # type: ignore[arg-type]
        location_city=profile.location_city,
        location_country=profile.location_country,
        seniority=profile.seniority,
        total_years_experience=float(profile.total_years_experience),
        completeness=profile.completeness,
        completeness_missing=missing,
        visibility=profile.visibility,
        job_search_status=profile.job_search_status,
        share_salary_on_apply=profile.share_salary_on_apply,
        onboarding_completed=profile.onboarding_completed_at is not None,
    )


async def update_profile(db: AsyncSession, ctx: RequestContext, data: ProfileUpdate) -> ProfileOut:
    profile = await get_profile_row(db, ctx)
    values = data.model_dump(exclude_unset=True, mode="json")
    if "full_name" in values:
        name = values.pop("full_name")
        if name:
            ctx.user.full_name = name
    for k, v in values.items():
        setattr(profile, k, v)
    await db.commit()
    return await profile_out(db, ctx)


# ------------------------------------------------------------------ experience & education


async def list_experiences(db: AsyncSession, ctx: RequestContext) -> list[CandidateExperience]:
    stmt = (
        select(CandidateExperience)
        .where(CandidateExperience.candidate_id == _cid(ctx))
        .order_by(
            CandidateExperience.is_current.desc(),
            CandidateExperience.end_date.desc().nulls_first(),
            CandidateExperience.start_date.desc(),
        )
    )
    return list((await db.scalars(stmt)).all())


async def _get_owned(db: AsyncSession, model: Any, ctx: RequestContext, row_id: uuid.UUID) -> Any:
    row = await db.get(model, row_id)
    if row is None or row.candidate_id != _cid(ctx):
        raise not_found("Item")
    return row


async def create_experience(
    db: AsyncSession, ctx: RequestContext, data: ExperienceIn
) -> CandidateExperience:
    row = CandidateExperience(id=uuid7(), candidate_id=_cid(ctx), **data.model_dump())
    db.add(row)
    await db.flush()
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()
    return row


async def update_experience(
    db: AsyncSession, ctx: RequestContext, row_id: uuid.UUID, data: ExperienceIn
) -> CandidateExperience:
    row = await _get_owned(db, CandidateExperience, ctx, row_id)
    for k, v in data.model_dump().items():
        setattr(row, k, v)
    await db.flush()
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()
    return row


async def delete_owned(
    db: AsyncSession, ctx: RequestContext, model: Any, row_id: uuid.UUID
) -> None:
    row = await _get_owned(db, model, ctx, row_id)
    await db.delete(row)
    await db.flush()
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()


async def list_educations(db: AsyncSession, ctx: RequestContext) -> list[CandidateEducation]:
    stmt = (
        select(CandidateEducation)
        .where(CandidateEducation.candidate_id == _cid(ctx))
        .order_by(CandidateEducation.end_date.desc().nulls_first())
    )
    return list((await db.scalars(stmt)).all())


async def create_education(
    db: AsyncSession, ctx: RequestContext, data: EducationIn
) -> CandidateEducation:
    row = CandidateEducation(id=uuid7(), candidate_id=_cid(ctx), **data.model_dump())
    db.add(row)
    await db.flush()
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()
    return row


async def update_education(
    db: AsyncSession, ctx: RequestContext, row_id: uuid.UUID, data: EducationIn
) -> CandidateEducation:
    row = await _get_owned(db, CandidateEducation, ctx, row_id)
    for k, v in data.model_dump().items():
        setattr(row, k, v)
    await db.commit()
    return row


# ------------------------------------------------------------------ skills


async def list_skills(db: AsyncSession, candidate_id: uuid.UUID) -> list[CandidateSkillOut]:
    rows = await db.execute(
        select(CandidateSkill, Skill)
        .join(Skill, Skill.id == CandidateSkill.skill_id)
        .where(CandidateSkill.candidate_id == candidate_id)
        .order_by(CandidateSkill.years.desc().nulls_last(), Skill.name)
    )
    return [
        CandidateSkillOut(
            skill_id=s.id,
            name=s.name,
            category=s.category,
            years=float(cs.years) if cs.years is not None else None,
            proficiency=cs.proficiency,
            source=cs.source,
            is_verified=s.is_verified,
        )
        for cs, s in rows.all()
    ]


async def replace_skills(
    db: AsyncSession, ctx: RequestContext, items: list[SkillIn]
) -> list[CandidateSkillOut]:
    if len(items) > 100:
        raise AppError(422, "too_many_skills", "A profile can list at most 100 skills")
    resolved = await skills.resolve(db, [i.name for i in items])
    by_skill: dict[int, SkillIn] = {}
    for item in items:
        skill = resolved.get(skills.clean(item.name))
        if skill is not None:
            by_skill[skill.id] = item  # later duplicates win
    cid = _cid(ctx)
    await db.execute(delete(CandidateSkill).where(CandidateSkill.candidate_id == cid))
    for skill_id, item in by_skill.items():
        db.add(
            CandidateSkill(
                candidate_id=cid,
                skill_id=skill_id,
                years=Decimal(str(item.years)) if item.years is not None else None,
                proficiency=item.proficiency,
            )
        )
    await db.flush()
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()
    return await list_skills(db, cid)


# ------------------------------------------------------------------ preferences


async def get_preferences(db: AsyncSession, ctx: RequestContext) -> Preferences:
    prefs = await db.get(CandidatePreferences, _cid(ctx))
    return Preferences.model_validate(prefs) if prefs else Preferences()


async def put_preferences(db: AsyncSession, ctx: RequestContext, data: Preferences) -> Preferences:
    cid = _cid(ctx)
    prefs = await db.get(CandidatePreferences, cid)
    if prefs is None:
        prefs = CandidatePreferences(candidate_id=cid)
        db.add(prefs)
    for k, v in data.model_dump(mode="json").items():
        setattr(prefs, k, v)
    await db.flush()
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()
    return Preferences.model_validate(prefs)


# ------------------------------------------------------------------ consent & privacy


async def latest_consents(db: AsyncSession, user_id: uuid.UUID) -> dict[ConsentType, Consent]:
    rows = (
        await db.scalars(
            select(Consent).where(Consent.user_id == user_id).order_by(Consent.created_at)
        )
    ).all()
    return {c.consent_type: c for c in rows}


async def has_consent(db: AsyncSession, user_id: uuid.UUID, ctype: ConsentType) -> bool:
    c = (await latest_consents(db, user_id)).get(ctype)
    return bool(c and c.granted)


async def list_consents(db: AsyncSession, ctx: RequestContext) -> list[ConsentOut]:
    return [
        ConsentOut(
            consent_type=c.consent_type,
            version=c.version,
            granted=c.granted,
            created_at=c.created_at,
        )
        for c in (await latest_consents(db, ctx.user_id)).values()
    ]


async def record_consent(
    db: AsyncSession, ctx: RequestContext, ctype: ConsentType, granted: bool
) -> None:
    db.add(
        Consent(
            user_id=ctx.user_id,
            consent_type=ctype,
            version=settings.privacy_version,
            granted=granted,
            ip=ctx.client.ip,
        )
    )
    if ctype is ConsentType.discoverability and not granted:
        profile = await get_profile_row(db, ctx)
        profile.visibility = CandidateVisibility.private
    await db.commit()


async def update_privacy(
    db: AsyncSession, ctx: RequestContext, data: PrivacyIn
) -> CandidateProfile:
    profile = await get_profile_row(db, ctx)
    if (
        data.visibility is CandidateVisibility.discoverable
        and profile.visibility is not CandidateVisibility.discoverable
    ):
        if not data.discoverability_consent and not await has_consent(
            db, ctx.user_id, ConsentType.discoverability
        ):
            raise AppError(
                403,
                "consent_required",
                "Agree to be discoverable by companies before making your profile visible",
            )
        if data.discoverability_consent:
            db.add(
                Consent(
                    user_id=ctx.user_id,
                    consent_type=ConsentType.discoverability,
                    version=settings.privacy_version,
                    granted=True,
                    ip=ctx.client.ip,
                )
            )
    profile.visibility = data.visibility
    profile.job_search_status = data.job_search_status
    profile.share_salary_on_apply = data.share_salary_on_apply
    await db.commit()
    return profile


async def list_blocks(db: AsyncSession, ctx: RequestContext) -> list[BlockedCompany]:
    rows = await db.execute(
        select(Company.id, Company.name, Company.slug)
        .join(CandidateCompanyBlock, CandidateCompanyBlock.company_id == Company.id)
        .where(CandidateCompanyBlock.candidate_id == _cid(ctx))
        .order_by(Company.name)
    )
    return [BlockedCompany(company_id=r.id, name=r.name, slug=r.slug) for r in rows.all()]


async def block_company(db: AsyncSession, ctx: RequestContext, slug: str) -> list[BlockedCompany]:
    company = await db.scalar(select(Company).where(Company.slug == slug))
    if company is None:
        raise not_found("Company")
    existing = await db.get(CandidateCompanyBlock, (_cid(ctx), company.id))
    if existing is None:
        db.add(CandidateCompanyBlock(candidate_id=_cid(ctx), company_id=company.id))
        await db.commit()
    return await list_blocks(db, ctx)


async def unblock_company(db: AsyncSession, ctx: RequestContext, company_id: uuid.UUID) -> None:
    await db.execute(
        delete(CandidateCompanyBlock).where(
            CandidateCompanyBlock.candidate_id == _cid(ctx),
            CandidateCompanyBlock.company_id == company_id,
        )
    )
    await db.commit()


# ------------------------------------------------------------------ resumes


def sniff_resume(data: bytes) -> str:
    """Identify PDF/DOCX from content, never from the client-supplied type or name."""
    if data.startswith(b"%PDF-"):
        return PDF_MIME
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return DOCX_MIME
        except zipfile.BadZipFile:
            pass
    raise AppError(415, "unsupported_file", "Upload a PDF or Word (.docx) resume")


def safe_filename(name: str | None, mime: str) -> str:
    base = re.sub(
        r"[^A-Za-z0-9._ -]+", "_", (name or "resume").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    )
    base = base.strip(" .")[:150] or "resume"
    ext = ".pdf" if mime == PDF_MIME else ".docx"
    return base if base.lower().endswith(ext) else f"{base}{ext}"


async def list_resumes(db: AsyncSession, ctx: RequestContext) -> list[Resume]:
    stmt = (
        select(Resume)
        .where(Resume.candidate_id == _cid(ctx), Resume.deleted_at.is_(None))
        .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def get_resume(db: AsyncSession, ctx: RequestContext, resume_id: uuid.UUID) -> Resume:
    resume = await db.get(Resume, resume_id)
    if resume is None or resume.candidate_id != _cid(ctx) or resume.deleted_at is not None:
        raise not_found("Resume")
    return resume


async def upload_resume(
    db: AsyncSession, ctx: RequestContext, filename: str | None, data: bytes
) -> Resume:
    if len(data) > MAX_RESUME_BYTES:
        raise AppError(413, "file_too_large", "Resumes must be 5 MB or smaller")
    if not data:
        raise AppError(422, "empty_file", "The uploaded file is empty")
    mime = sniff_resume(data)
    existing = await list_resumes(db, ctx)
    if len(existing) >= MAX_RESUMES:
        raise AppError(409, "too_many_resumes", f"Delete a resume first (limit {MAX_RESUMES})")
    resume = Resume(
        id=uuid7(),
        candidate_id=_cid(ctx),
        original_filename=safe_filename(filename, mime),
        mime_type=mime,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        is_primary=not existing,
        status=ResumeStatus.uploaded,
    )
    db.add(resume)
    await db.flush()
    db.add(ResumeFile(resume_id=resume.id, candidate_id=resume.candidate_id, data=data))
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()
    return resume


async def set_primary(db: AsyncSession, ctx: RequestContext, resume_id: uuid.UUID) -> None:
    resume = await get_resume(db, ctx, resume_id)
    await db.execute(
        update(Resume)
        .where(Resume.candidate_id == _cid(ctx), Resume.is_primary.is_(True))
        .values(is_primary=False)
    )
    resume.is_primary = True
    await db.commit()


async def delete_resume(
    db: AsyncSession, ctx: RequestContext, resume_id: uuid.UUID, force: bool = False
) -> None:
    from app.core.enums import TERMINAL_STAGES
    from app.modules.applications.models import Application

    resume = await get_resume(db, ctx, resume_id)
    in_use = await db.scalar(
        select(Application.id).where(
            Application.resume_id == resume_id, Application.stage.not_in(list(TERMINAL_STAGES))
        )
    )
    if in_use is not None and not force:
        raise AppError(
            409, "resume_in_use", "This resume is attached to an open application. Delete anyway?"
        )
    was_primary = resume.is_primary
    resume.deleted_at, resume.is_primary = _now(), False
    resume.extracted_text = resume.parsed_data = None
    await db.execute(delete(ResumeFile).where(ResumeFile.resume_id == resume.id))
    await db.flush()
    if was_primary:
        nxt = await db.scalar(
            select(Resume)
            .where(Resume.candidate_id == _cid(ctx), Resume.deleted_at.is_(None))
            .order_by(Resume.created_at.desc())
        )
        if nxt is not None:
            nxt.is_primary = True
    await recompute(db, await get_profile_row(db, ctx))
    await db.commit()


async def resume_bytes(db: AsyncSession, resume: Resume) -> bytes:
    data = await db.scalar(select(ResumeFile.data).where(ResumeFile.resume_id == resume.id))
    if data is None:
        raise not_found("Resume file")
    return data


# ------------------------------------------------------------------ export & deletion


async def export_data(db: AsyncSession, ctx: RequestContext) -> dict[str, Any]:
    profile = await profile_out(db, ctx)
    return {
        "exported_at": _now().isoformat(),
        "account": {
            "email": ctx.user.email,
            "full_name": ctx.user.full_name,
            "created_at": ctx.user.created_at.isoformat(),
        },
        "profile": profile.model_dump(mode="json"),
        "experiences": [
            {c.name: getattr(e, c.name) for c in CandidateExperience.__table__.columns}  # type: ignore[attr-defined]
            for e in await list_experiences(db, ctx)
        ],
        "educations": [
            {c.name: getattr(e, c.name) for c in CandidateEducation.__table__.columns}  # type: ignore[attr-defined]
            for e in await list_educations(db, ctx)
        ],
        "skills": [s.model_dump(mode="json") for s in await list_skills(db, _cid(ctx))],
        "preferences": (await get_preferences(db, ctx)).model_dump(mode="json"),
        "consents": [c.model_dump(mode="json") for c in await list_consents(db, ctx)],
        "resumes": [
            {
                "id": str(r.id),
                "filename": r.original_filename,
                "uploaded_at": r.created_at.isoformat(),
            }
            for r in await list_resumes(db, ctx)
        ],
    }


async def delete_account(db: AsyncSession, ctx: RequestContext, password: str) -> None:
    if not verify_password(ctx.user.password_hash, password):
        raise forbidden("Password is incorrect", code="invalid_credentials")
    from app.modules.applications.service import scrub_candidate_applications

    await scrub_candidate_applications(db, ctx)
    # Cascades remove the profile, experience, skills, preferences, resumes and sessions.
    user = await db.get(User, ctx.user_id)
    assert user is not None
    await db.delete(user)
    await db.commit()


# ------------------------------------------------------------------ resume import


async def apply_parsed_resume(
    db: AsyncSession,
    ctx: RequestContext,
    resume_id: uuid.UUID,
    sections: list[str],
    overwrite: bool,
) -> dict[str, Any]:
    from app.ai.schemas import ParsedResume
    from app.core.enums import DataSource

    resume = await get_resume(db, ctx, resume_id)
    if resume.status is not ResumeStatus.parsed or not resume.parsed_data:
        raise AppError(409, "resume_not_parsed", "This resume hasn't been read yet")
    parsed = ParsedResume.model_validate(
        {k: v for k, v in resume.parsed_data.items() if not k.startswith("_")}
    )
    profile = await get_profile_row(db, ctx)
    cid = _cid(ctx)
    result: dict[str, Any] = {
        "profile_fields": [],
        "experiences_added": 0,
        "educations_added": 0,
        "skills_added": 0,
    }

    if "profile" in sections:
        proposed = {
            "headline": parsed.headline,
            "summary": parsed.summary,
            "phone": parsed.phone,
            "location_city": parsed.location_city,
            "location_country": (parsed.location_country or "").upper() or None,
            "seniority": parsed.seniority,
        }
        for field, value in proposed.items():
            if value and (overwrite or not getattr(profile, field)):
                setattr(profile, field, value)
                result["profile_fields"].append(field)
        if parsed.links and (overwrite or not profile.links):
            profile.links = [
                {"label": _link_label(u), "url": u if u.startswith("http") else f"https://{u}"}
                for u in parsed.links[:8]
            ]
            result["profile_fields"].append("links")

    if "experiences" in sections:
        existing = {
            (e.title.lower(), e.company_name.lower()) for e in await list_experiences(db, ctx)
        }
        for e in parsed.experiences:
            key = (e.title.lower(), e.company_name.lower())
            if e.start_date is None or key in existing:
                continue
            if e.end_date and e.end_date < e.start_date:
                continue
            db.add(
                CandidateExperience(
                    id=uuid7(),
                    candidate_id=cid,
                    title=e.title,
                    company_name=e.company_name,
                    location=e.location,
                    start_date=min(e.start_date, date.today()),
                    end_date=None if e.is_current else e.end_date,
                    is_current=e.is_current,
                    description=e.description,
                    source=DataSource.resume,
                )
            )
            existing.add(key)
            result["experiences_added"] += 1

    if "educations" in sections:
        existing_edu = {e.institution.lower() for e in await list_educations(db, ctx)}
        for ed in parsed.educations:
            if ed.institution.lower() in existing_edu:
                continue
            db.add(
                CandidateEducation(
                    id=uuid7(),
                    candidate_id=cid,
                    institution=ed.institution,
                    degree=ed.degree,
                    field_of_study=ed.field_of_study,
                    start_date=ed.start_date,
                    end_date=ed.end_date,
                    source=DataSource.resume,
                )
            )
            existing_edu.add(ed.institution.lower())
            result["educations_added"] += 1

    if "skills" in sections and parsed.skills:
        current = {s.skill_id for s in await list_skills(db, cid)}
        resolved = await skills.resolve(db, [s.name for s in parsed.skills])
        for ps in parsed.skills:
            skill = resolved.get(skills.clean(ps.name))
            if skill is None or skill.id in current:
                continue
            db.add(
                CandidateSkill(
                    candidate_id=cid,
                    skill_id=skill.id,
                    years=Decimal(str(ps.years)) if ps.years is not None else None,
                    source=DataSource.resume,
                )
            )
            current.add(skill.id)
            result["skills_added"] += 1

    resume.applied_to_profile_at = _now()
    await db.flush()
    await recompute(db, profile)
    await db.commit()
    return result


def _link_label(url: str) -> str:
    for host, label in (("linkedin", "LinkedIn"), ("github", "GitHub"), ("gitlab", "GitLab")):
        if host in url.lower():
            return label
    return "Website"
