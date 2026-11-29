"""Applications, pipeline, interviews, access grants, contact requests and notifications."""

import itertools
import statistics
import uuid
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.enums import (
    TERMINAL_STAGES,
    ActorType,
    ApplicationStage,
    ContactStatus,
    GrantSource,
    InterviewStatus,
    JobStatus,
    ResumeStatus,
)
from app.core.errors import AppError, conflict, forbidden, not_found
from app.core.ids import uuid7
from app.core.permissions import Permission
from app.modules.applications.models import (
    Application,
    ApplicationEvent,
    ApplicationNote,
    CandidateAccessGrant,
    ContactRequest,
    Interview,
    Notification,
)
from app.modules.applications.schemas import (
    COARSE,
    BulkFailure,
    BulkResult,
    CandidateApplicationOut,
    CandidateBrief,
    CompanyApplicationDetail,
    CompanyApplicationOut,
    CompanyContactOut,
    ContactRequestOut,
    FunnelOut,
    FunnelStage,
    GrantOut,
    InterviewIn,
    InterviewOut,
    InterviewUpdate,
    JobRef,
    JobStats,
    NoteOut,
    OverviewOut,
    StageEvent,
    TimelineEntry,
    UpcomingInterview,
    WeekCount,
)
from app.modules.audit import service as audit
from app.modules.candidates.models import (
    CandidateEducation,
    CandidateExperience,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
    Resume,
)
from app.modules.companies.models import Company
from app.modules.identity.models import User
from app.modules.jobs.models import Job
from app.modules.matching import engine
from app.modules.matching.features import load_candidates, load_jobs
from app.modules.skills.models import Skill

S = ApplicationStage
TRANSITIONS: dict[ApplicationStage, set[ApplicationStage]] = {
    S.applied: {S.screening, S.shortlisted, S.interviewing, S.rejected},
    S.screening: {S.shortlisted, S.interviewing, S.rejected},
    S.shortlisted: {S.interviewing, S.offer, S.rejected},
    S.interviewing: {S.offer, S.rejected, S.shortlisted},
    S.offer: {S.hired, S.rejected},
    S.rejected: {S.screening},  # reopen: admin only
    S.hired: set(),
    S.withdrawn: set(),
}
FUNNEL = [S.applied, S.screening, S.shortlisted, S.interviewing, S.offer, S.hired]
CONTACT_TTL_DAYS = 14
TOMBSTONE = {"deleted": True, "full_name": "Deleted candidate"}


def _now() -> datetime:
    return datetime.now(UTC)


def allowed_transitions(ctx: RequestContext, stage: ApplicationStage) -> list[ApplicationStage]:
    out = sorted(TRANSITIONS[stage], key=lambda s: list(S).index(s))
    if stage is S.rejected and not ctx.has(Permission.application_reopen):
        return []
    return out


# ------------------------------------------------------------------ notifications


async def notify_user(
    db: AsyncSession, user_id: uuid.UUID, type_: str, payload: dict[str, Any]
) -> None:
    # Core INSERT without RETURNING: the row belongs to another user, so the
    # recipient-only SELECT policy must not be needed to write it.
    await db.execute(
        insert(Notification.__table__).values(  # type: ignore[arg-type]
            id=uuid7(), user_id=user_id, type=type_, payload=payload
        )
    )


async def notify_company(
    db: AsyncSession, company_id: uuid.UUID, type_: str, payload: dict[str, Any]
) -> None:
    """Fan out to the company's active members without exposing its member list."""
    import json

    await db.execute(
        text("SELECT cp_notify_company(:c, :t, CAST(:p AS jsonb))"),
        {"c": company_id, "t": type_, "p": json.dumps(payload, default=str)},
    )


async def _candidate_user_id(db: AsyncSession, candidate_id: uuid.UUID | None) -> uuid.UUID | None:
    if candidate_id is None:
        return None
    return await db.scalar(
        select(CandidateProfile.user_id).where(CandidateProfile.id == candidate_id)
    )


async def list_notifications(
    db: AsyncSession, ctx: RequestContext, unread: bool, limit: int
) -> list[Notification]:
    stmt = select(Notification).where(Notification.user_id == ctx.user_id)
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    return list(
        (await db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit))).all()
    )


async def mark_read(
    db: AsyncSession, ctx: RequestContext, ids: list[uuid.UUID], all_: bool
) -> None:
    stmt = update(Notification).where(
        Notification.user_id == ctx.user_id, Notification.read_at.is_(None)
    )
    if not all_:
        stmt = stmt.where(Notification.id.in_(ids))
    await db.execute(stmt.values(read_at=_now()))
    await db.commit()


# ------------------------------------------------------------------ access grants


async def has_active_grant(
    db: AsyncSession, company_id: uuid.UUID, candidate_id: uuid.UUID
) -> bool:
    return (
        await db.scalar(
            select(CandidateAccessGrant.id)
            .where(
                CandidateAccessGrant.company_id == company_id,
                CandidateAccessGrant.candidate_id == candidate_id,
                CandidateAccessGrant.revoked_at.is_(None),
            )
            .limit(1)
        )
    ) is not None


async def _grant(
    db: AsyncSession,
    company_id: uuid.UUID,
    candidate_id: uuid.UUID,
    source: GrantSource,
    source_id: uuid.UUID,
) -> None:
    exists = await db.scalar(
        select(CandidateAccessGrant.id).where(
            CandidateAccessGrant.company_id == company_id,
            CandidateAccessGrant.candidate_id == candidate_id,
            CandidateAccessGrant.source == source,
            CandidateAccessGrant.revoked_at.is_(None),
        )
    )
    if exists is None:
        db.add(
            CandidateAccessGrant(
                id=uuid7(),
                company_id=company_id,
                candidate_id=candidate_id,
                source=source,
                source_id=source_id,
            )
        )


async def list_grants(db: AsyncSession, ctx: RequestContext) -> list[GrantOut]:
    rows = (
        await db.execute(
            select(CandidateAccessGrant, Company.name, Company.slug)
            .join(Company, Company.id == CandidateAccessGrant.company_id)
            .where(
                CandidateAccessGrant.candidate_id == ctx.candidate_id,
                CandidateAccessGrant.revoked_at.is_(None),
            )
            .order_by(CandidateAccessGrant.granted_at.desc())
        )
    ).all()
    return [
        GrantOut(id=g.id, company_name=n, company_slug=s, source=g.source, granted_at=g.granted_at)
        for g, n, s in rows
    ]


async def revoke_grant(db: AsyncSession, ctx: RequestContext, grant_id: uuid.UUID) -> None:
    grant = await db.get(CandidateAccessGrant, grant_id)
    if grant is None or grant.candidate_id != ctx.candidate_id or grant.revoked_at is not None:
        raise not_found("Access grant")
    grant.revoked_at = _now()
    await db.commit()


# ------------------------------------------------------------------ snapshot


async def _snapshot(db: AsyncSession, ctx: RequestContext) -> dict[str, Any]:
    p = await db.get(CandidateProfile, ctx.candidate_id)
    assert p is not None
    exps = (
        await db.scalars(
            select(CandidateExperience)
            .where(CandidateExperience.candidate_id == p.id)
            .order_by(CandidateExperience.is_current.desc(), CandidateExperience.start_date.desc())
        )
    ).all()
    edus = (
        await db.scalars(select(CandidateEducation).where(CandidateEducation.candidate_id == p.id))
    ).all()
    skills = (
        await db.execute(
            select(Skill.name, CandidateSkill.years)
            .join(CandidateSkill, CandidateSkill.skill_id == Skill.id)
            .where(CandidateSkill.candidate_id == p.id)
            .order_by(CandidateSkill.years.desc().nulls_last(), Skill.name)
        )
    ).all()
    snap: dict[str, Any] = {
        "full_name": ctx.user.full_name,
        "email": ctx.user.email,
        "phone": p.phone,
        "links": p.links or [],
        "headline": p.headline,
        "summary": p.summary,
        "location": {"city": p.location_city, "country": p.location_country},
        "seniority": p.seniority.value if p.seniority else None,
        "total_years": float(p.total_years_experience or 0),
        "experiences": [
            {
                "title": e.title,
                "company_name": e.company_name,
                "industry": e.company_industry,
                "start_date": e.start_date.isoformat(),
                "end_date": e.end_date.isoformat() if e.end_date else None,
                "is_current": e.is_current,
                "description": e.description,
            }
            for e in exps
        ],
        "educations": [
            {
                "institution": e.institution,
                "degree": e.degree,
                "field_of_study": e.field_of_study,
                "end_date": e.end_date.isoformat() if e.end_date else None,
            }
            for e in edus
        ],
        "skills": [{"name": n, "years": float(y) if y is not None else None} for n, y in skills],
        "captured_at": _now().isoformat(),
    }
    if p.share_salary_on_apply:
        prefs = await db.get(CandidatePreferences, p.id)
        if prefs and prefs.min_salary:
            snap["salary_expectation"] = {
                "min": prefs.min_salary,
                "currency": prefs.salary_currency,
                "period": prefs.salary_period.value,
            }
    return snap


# ------------------------------------------------------------------ candidate: apply & track


async def apply(
    db: AsyncSession,
    ctx: RequestContext,
    job_id: uuid.UUID,
    resume_id: uuid.UUID | None,
    cover_letter: str | None,
) -> Application:
    assert ctx.candidate_id is not None
    job = await db.scalar(select(Job).where(Job.id == job_id, Job.status == JobStatus.published))
    if job is None:
        raise not_found("Job")
    if job.source_url:
        raise conflict("external_job", "Apply for this role on the company's careers page")
    existing = await db.scalar(
        select(Application.id).where(
            Application.job_id == job_id, Application.candidate_id == ctx.candidate_id
        )
    )
    if existing is not None:
        raise conflict("already_applied", "You've already applied to this job")
    if resume_id is not None:
        resume = await db.get(Resume, resume_id)
        if (
            resume is None
            or resume.candidate_id != ctx.candidate_id
            or resume.deleted_at is not None
        ):
            raise not_found("Resume")
    else:
        resume_id = await db.scalar(
            select(Resume.id).where(
                Resume.candidate_id == ctx.candidate_id,
                Resume.is_primary.is_(True),
                Resume.deleted_at.is_(None),
            )
        )

    c = (await load_candidates(db, [ctx.candidate_id], own=True))[ctx.candidate_id]
    j = (await load_jobs(db, [job_id]))[job_id]
    m = engine.score(c, j, "company_to_candidate")
    app = Application(
        id=uuid7(),
        job_id=job.id,
        company_id=job.company_id,
        candidate_id=ctx.candidate_id,
        resume_id=resume_id,
        cover_letter=cover_letter,
        profile_snapshot=await _snapshot(db, ctx),
        match_score=m.score,
        match_explanation={
            "score": m.score,
            "band": m.band,
            "components": m.components,
            "highlights": m.highlights,
            "gaps": m.gaps,
            "ranking_version": m.ranking_version,
        },
    )
    db.add(app)
    await db.flush()
    db.add(
        ApplicationEvent(
            id=uuid7(),
            application_id=app.id,
            company_id=job.company_id,
            actor_user_id=ctx.user_id,
            actor_type=ActorType.candidate,
            to_stage=S.applied,
        )
    )
    await _grant(db, job.company_id, ctx.candidate_id, GrantSource.application, app.id)
    await notify_company(
        db,
        job.company_id,
        "application.received",
        {
            "application_id": str(app.id),
            "job_id": str(job.id),
            "job_title": job.title,
            "candidate_name": ctx.user.full_name,
        },
    )
    await db.commit()
    await db.refresh(app)
    return app


async def _job_refs(db: AsyncSession, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, JobRef]:
    if not job_ids:
        return {}
    rows = (
        await db.execute(
            select(Job.id, Job.title, Job.status, Company.name, Company.slug)
            .join(Company, Company.id == Job.company_id)
            .where(Job.id.in_(job_ids))
        )
    ).all()
    return {
        r.id: JobRef(
            id=r.id, title=r.title, company_name=r.name, company_slug=r.slug, status=r.status.value
        )
        for r in rows
    }


async def candidate_applications(
    db: AsyncSession, ctx: RequestContext, app_id: uuid.UUID | None = None
) -> list[CandidateApplicationOut]:
    stmt = select(Application).where(Application.candidate_id == ctx.candidate_id)
    if app_id:
        stmt = stmt.where(Application.id == app_id)
    apps = list((await db.scalars(stmt.order_by(Application.created_at.desc()))).all())
    if app_id and not apps:
        raise not_found("Application")
    ids = [a.id for a in apps]
    # Candidates may read jobs they applied to even after they close.
    refs = await _job_refs(db, [a.job_id for a in apps])
    events: dict[uuid.UUID, list[ApplicationEvent]] = defaultdict(list)
    for e in (
        await db.scalars(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id.in_(ids))
            .order_by(ApplicationEvent.created_at)
        )
    ).all():
        events[e.application_id].append(e)
    interviews: dict[uuid.UUID, list[Interview]] = defaultdict(list)
    for iv in (
        await db.scalars(
            select(Interview)
            .where(
                Interview.application_id.in_(ids),
                Interview.status == InterviewStatus.scheduled,
                Interview.scheduled_at >= _now() - timedelta(hours=2),
            )
            .order_by(Interview.scheduled_at)
        )
    ).all():
        interviews[iv.application_id].append(iv)
    resumes = (
        dict(
            (
                await db.execute(
                    select(Resume.id, Resume.original_filename).where(
                        Resume.id.in_([a.resume_id for a in apps if a.resume_id])
                    )
                )
            ).all()
        )
        if apps
        else {}
    )

    out = []
    for a in apps:
        timeline: list[TimelineEntry] = []
        for e in events.get(a.id, []):
            status = COARSE[e.to_stage]
            if not timeline or timeline[-1].status != status:
                timeline.append(TimelineEntry(status=status, at=e.created_at))
        out.append(
            CandidateApplicationOut(
                id=a.id,
                job=refs.get(a.job_id)
                or JobRef(
                    id=a.job_id,
                    title="Job unavailable",
                    company_name="",
                    company_slug="",
                    status="archived",
                ),
                status=COARSE[a.stage],
                applied_at=a.created_at,
                updated_at=a.stage_changed_at,
                resume_filename=resumes.get(a.resume_id) if a.resume_id else None,
                upcoming_interviews=[
                    UpcomingInterview(
                        round=i.round,
                        kind=i.kind,
                        scheduled_at=i.scheduled_at,
                        duration_min=i.duration_min,
                        location_or_link=i.location_or_link,
                    )
                    for i in interviews.get(a.id, [])
                ],
                timeline=timeline,
            )
        )
    return out


async def withdraw(
    db: AsyncSession, ctx: RequestContext, app_id: uuid.UUID, revoke_access: bool
) -> None:
    app = await db.scalar(
        select(Application)
        .where(Application.id == app_id, Application.candidate_id == ctx.candidate_id)
        .with_for_update()
    )
    if app is None:
        raise not_found("Application")
    if app.stage in TERMINAL_STAGES:
        raise conflict("invalid_transition", "This application is already closed")
    prev = app.stage
    app.stage, app.stage_changed_at = S.withdrawn, _now()
    db.add(
        ApplicationEvent(
            id=uuid7(),
            application_id=app.id,
            company_id=app.company_id,
            actor_user_id=ctx.user_id,
            actor_type=ActorType.candidate,
            from_stage=prev,
            to_stage=S.withdrawn,
        )
    )
    if revoke_access:
        await db.execute(
            update(CandidateAccessGrant)
            .where(
                CandidateAccessGrant.candidate_id == ctx.candidate_id,
                CandidateAccessGrant.company_id == app.company_id,
                CandidateAccessGrant.revoked_at.is_(None),
            )
            .values(revoked_at=_now())
        )
    await notify_company(
        db,
        app.company_id,
        "application.withdrawn",
        {"application_id": str(app.id), "candidate_name": ctx.user.full_name},
    )
    await db.commit()


async def scrub_candidate_applications(db: AsyncSession, ctx: RequestContext) -> None:
    """Before account deletion: keep funnel rows, remove everything personal."""
    await db.execute(
        update(Application)
        .where(Application.candidate_id == ctx.candidate_id)
        .values(profile_snapshot=TOMBSTONE, cover_letter=None, resume_id=None)
    )


# ------------------------------------------------------------------ candidate: contact requests


async def candidate_contact_requests(
    db: AsyncSession, ctx: RequestContext
) -> list[ContactRequestOut]:
    rows = (
        await db.execute(
            select(ContactRequest, Company.name, Company.slug, Job.title)
            .join(Company, Company.id == ContactRequest.company_id)
            .outerjoin(Job, Job.id == ContactRequest.job_id)
            .where(ContactRequest.candidate_id == ctx.candidate_id)
            .order_by(ContactRequest.created_at.desc())
        )
    ).all()
    now = _now()
    return [
        ContactRequestOut(
            id=r.id,
            company_name=n,
            company_slug=s,
            job_id=r.job_id,
            job_title=t,
            message=r.message,
            status=ContactStatus.expired
            if r.status is ContactStatus.pending and r.expires_at <= now
            else r.status,
            created_at=r.created_at,
            expires_at=r.expires_at,
        )
        for r, n, s, t in rows
    ]


async def respond_contact(
    db: AsyncSession, ctx: RequestContext, request_id: uuid.UUID, accept: bool
) -> None:
    req = await db.scalar(
        select(ContactRequest)
        .where(ContactRequest.id == request_id, ContactRequest.candidate_id == ctx.candidate_id)
        .with_for_update()
    )
    if req is None:
        raise not_found("Contact request")
    if req.status is not ContactStatus.pending or req.expires_at <= _now():
        raise conflict("not_pending", "This request is no longer open")
    req.status, req.responded_at = (
        (ContactStatus.accepted if accept else ContactStatus.declined),
        _now(),
    )
    if accept:
        assert ctx.candidate_id is not None
        await _grant(db, req.company_id, ctx.candidate_id, GrantSource.contact_request, req.id)
        if req.sender_id:
            await notify_user(
                db,
                req.sender_id,
                "contact_request.accepted",
                {"candidate_id": str(ctx.candidate_id), "candidate_name": ctx.user.full_name},
            )
    await db.commit()


# ------------------------------------------------------------------ company: contact requests


async def send_contact_request(
    db: AsyncSession,
    ctx: RequestContext,
    candidate_id: uuid.UUID,
    job_id: uuid.UUID | None,
    message: str,
) -> ContactRequest:
    visible = await db.scalar(
        select(CandidateProfile.id).where(CandidateProfile.id == candidate_id)
    )
    if visible is None:
        raise not_found("Candidate")
    if (
        job_id is not None
        and await db.scalar(
            select(Job.id).where(Job.id == job_id, Job.company_id == ctx.company_id)
        )
        is None
    ):
        raise not_found("Job")
    pending = await db.scalar(
        select(ContactRequest).where(
            ContactRequest.company_id == ctx.company_id,
            ContactRequest.candidate_id == candidate_id,
            ContactRequest.status == ContactStatus.pending,
        )
    )
    if pending is not None:
        if pending.expires_at > _now():
            raise conflict(
                "already_pending", "You already have a pending request with this candidate"
            )
        pending.status = ContactStatus.expired
        await db.flush()
    req = ContactRequest(
        id=uuid7(),
        company_id=ctx.company_id,
        job_id=job_id,
        candidate_id=candidate_id,
        sender_id=ctx.user_id,
        message=message,
        expires_at=_now() + timedelta(days=CONTACT_TTL_DAYS),
    )
    db.add(req)
    user_id = await _candidate_user_id(db, candidate_id)
    company = await db.get(Company, ctx.company_id)
    if user_id and company:
        await notify_user(
            db,
            user_id,
            "contact_request.received",
            {"request_id": str(req.id), "company_name": company.name},
        )
    await audit.record(
        db, ctx, "contact_request.sent", target_type="candidate", target_id=candidate_id
    )
    await db.commit()
    return req


async def company_contact_requests(
    db: AsyncSession, ctx: RequestContext
) -> list[CompanyContactOut]:
    rows = (
        await db.execute(
            select(ContactRequest, Job.title)
            .outerjoin(Job, Job.id == ContactRequest.job_id)
            .where(ContactRequest.company_id == ctx.company_id)
            .order_by(ContactRequest.created_at.desc())
            .limit(200)
        )
    ).all()
    now = _now()
    return [
        CompanyContactOut(
            id=r.id,
            candidate_id=r.candidate_id,
            job_title=t,
            message=r.message,
            status=ContactStatus.expired
            if r.status is ContactStatus.pending and r.expires_at <= now
            else r.status,
            created_at=r.created_at,
        )
        for r, t in rows
    ]


# ------------------------------------------------------------------ company: applications


async def _briefs(db: AsyncSession, apps: list[Application]) -> dict[uuid.UUID, CandidateBrief]:
    out: dict[uuid.UUID, CandidateBrief] = {}
    ids = [a.candidate_id for a in apps if a.candidate_id]
    names = (
        dict(
            (
                await db.execute(
                    select(CandidateProfile.id, User.full_name)
                    .join(User, User.id == CandidateProfile.user_id)
                    .where(CandidateProfile.id.in_(ids))
                )
            ).all()
        )
        if ids
        else {}
    )
    for a in apps:
        snap = a.profile_snapshot or {}
        live_name = names.get(a.candidate_id) if a.candidate_id else None
        exps = snap.get("experiences") or []
        out[a.id] = CandidateBrief(
            candidate_id=a.candidate_id,
            full_name=live_name or snap.get("full_name") or "Deleted candidate",
            title=exps[0]["title"] if exps else snap.get("headline"),
            seniority=snap.get("seniority"),
            total_years=float(snap.get("total_years") or 0),
            top_skills=[s["name"] for s in (snap.get("skills") or [])[:6]],
        )
    return out


async def list_company_applications(
    db: AsyncSession,
    ctx: RequestContext,
    job_id: uuid.UUID | None,
    stage: ApplicationStage | None,
    sort: str,
    limit: int = 200,
) -> list[CompanyApplicationOut]:
    stmt = (
        select(Application, Job.title)
        .join(Job, Job.id == Application.job_id)
        .where(Application.company_id == ctx.company_id)
    )
    if job_id:
        stmt = stmt.where(Application.job_id == job_id)
    if stage:
        stmt = stmt.where(Application.stage == stage)
    order = (
        (Application.match_score.desc().nulls_last(), Application.created_at.desc())
        if sort == "match"
        else (Application.created_at.desc(),)
    )
    rows = (await db.execute(stmt.order_by(*order).limit(limit))).all()
    briefs = await _briefs(db, [a for a, _ in rows])
    return [
        CompanyApplicationOut(
            id=a.id,
            job_id=a.job_id,
            job_title=t,
            candidate=briefs[a.id],
            stage=a.stage,
            source=a.source,
            match_score=float(a.match_score) if a.match_score is not None else None,
            applied_at=a.created_at,
            stage_changed_at=a.stage_changed_at,
        )
        for a, t in rows
    ]


async def _company_app(
    db: AsyncSession, ctx: RequestContext, app_id: uuid.UUID, lock: bool = False
) -> Application:
    stmt = select(Application).where(
        Application.id == app_id, Application.company_id == ctx.company_id
    )
    if lock:
        stmt = stmt.with_for_update()
    app = await db.scalar(stmt)
    if app is None:
        raise not_found("Application")
    return app


def _interview_out(
    iv: Interview, candidate_name: str | None = None, job_title: str | None = None
) -> InterviewOut:
    return InterviewOut(
        id=iv.id,
        application_id=iv.application_id,
        round=iv.round,
        kind=iv.kind,
        scheduled_at=iv.scheduled_at,
        duration_min=iv.duration_min,
        location_or_link=iv.location_or_link,
        status=iv.status,
        outcome=iv.outcome,
        feedback=iv.feedback,
        candidate_name=candidate_name,
        job_title=job_title,
    )


async def company_application_detail(
    db: AsyncSession, ctx: RequestContext, app_id: uuid.UUID
) -> CompanyApplicationDetail:
    app = await _company_app(db, ctx, app_id)
    job_title = await db.scalar(select(Job.title).where(Job.id == app.job_id)) or ""
    brief = (await _briefs(db, [app]))[app.id]
    users = {}
    events = (
        await db.scalars(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == app.id)
            .order_by(ApplicationEvent.created_at)
        )
    ).all()
    notes = (
        await db.scalars(
            select(ApplicationNote)
            .where(ApplicationNote.application_id == app.id)
            .order_by(ApplicationNote.created_at.desc())
        )
    ).all()
    user_ids = {e.actor_user_id for e in events if e.actor_user_id} | {
        n.author_id for n in notes if n.author_id
    }
    if user_ids:
        users = dict(
            (await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
        )
    interviews = (
        await db.scalars(
            select(Interview)
            .where(Interview.application_id == app.id)
            .order_by(Interview.scheduled_at)
        )
    ).all()
    resume_name = (
        await db.scalar(select(Resume.original_filename).where(Resume.id == app.resume_id))
        if app.resume_id
        else None
    )
    access = bool(app.candidate_id) and await has_active_grant(db, app.company_id, app.candidate_id)  # type: ignore[arg-type]
    await audit.record(
        db, ctx, "candidate.profile_viewed", target_type="application", target_id=app.id
    )
    await db.commit()
    return CompanyApplicationDetail(
        id=app.id,
        job_id=app.job_id,
        job_title=job_title,
        candidate=brief,
        stage=app.stage,
        source=app.source,
        match_score=float(app.match_score) if app.match_score is not None else None,
        applied_at=app.created_at,
        stage_changed_at=app.stage_changed_at,
        cover_letter=app.cover_letter,
        resume_id=app.resume_id,
        resume_filename=resume_name,
        snapshot=app.profile_snapshot or {},
        match_explanation=app.match_explanation,
        rejection_reason=app.rejection_reason,
        rejection_note=app.rejection_note,
        access_active=access,
        timeline=[
            StageEvent(
                from_stage=e.from_stage,
                to_stage=e.to_stage,
                actor_type=e.actor_type.value,
                actor_name=users.get(e.actor_user_id) if e.actor_user_id else None,
                reason=e.reason,
                at=e.created_at,
            )
            for e in events
        ],
        notes=[
            NoteOut(
                id=n.id,
                body=n.body,
                author_name=users.get(n.author_id) if n.author_id else None,
                created_at=n.created_at,
            )
            for n in notes
        ],
        interviews=[_interview_out(i) for i in interviews],
        allowed_transitions=allowed_transitions(ctx, app.stage),
    )


async def transition(
    db: AsyncSession,
    ctx: RequestContext,
    app_id: uuid.UUID,
    to: ApplicationStage,
    reason_code: Any = None,
    reason_text: str | None = None,
    notify: bool = True,
    actor_type: ActorType = ActorType.user,
    commit: bool = True,
) -> Application:
    app = await _company_app(db, ctx, app_id, lock=True)
    if to is S.withdrawn:
        raise forbidden(
            "Only the candidate can withdraw an application", code="candidate_only_transition"
        )
    if to not in TRANSITIONS[app.stage]:
        raise conflict("invalid_transition", f"Cannot move from {app.stage.value} to {to.value}")
    if app.stage is S.rejected and not ctx.has(Permission.application_reopen):
        raise forbidden("Only admins can reopen rejected applications")
    if to is S.rejected and reason_code is None:
        raise AppError(422, "validation_error", "A rejection reason is required")
    prev = app.stage
    app.stage, app.stage_changed_at = to, _now()
    if to is S.rejected:
        app.rejection_reason, app.rejection_note = reason_code, reason_text
    elif prev is S.rejected:
        app.rejection_reason = app.rejection_note = None
    db.add(
        ApplicationEvent(
            id=uuid7(),
            application_id=app.id,
            company_id=app.company_id,
            actor_user_id=ctx.user_id,
            actor_type=actor_type,
            from_stage=prev,
            to_stage=to,
            reason=reason_text,
        )
    )
    await audit.record(
        db,
        ctx,
        "application.stage_changed",
        target_type="application",
        target_id=app.id,
        metadata={
            "from": prev.value,
            "to": to.value,
            **({"reason": reason_code.value} if reason_code else {}),
        },
        actor_type=actor_type,
    )
    if notify and COARSE[prev] != COARSE[to]:
        user_id = await _candidate_user_id(db, app.candidate_id)
        title = await db.scalar(select(Job.title).where(Job.id == app.job_id))
        if user_id:
            await notify_user(
                db,
                user_id,
                "application.status_changed",
                {"application_id": str(app.id), "job_title": title, "status": COARSE[to]},
            )
    if commit:
        await db.commit()
    return app


async def bulk_transition(
    db: AsyncSession,
    ctx: RequestContext,
    ids: list[uuid.UUID],
    to: ApplicationStage,
    reason_code: Any,
    reason_text: str | None,
) -> BulkResult:
    ok: list[uuid.UUID] = []
    failed: list[BulkFailure] = []
    for app_id in dict.fromkeys(ids):
        try:
            async with db.begin_nested():
                await transition(db, ctx, app_id, to, reason_code, reason_text, commit=False)
            ok.append(app_id)
        except AppError as e:
            failed.append(BulkFailure(id=app_id, code=e.code))
    await db.commit()
    return BulkResult(succeeded=ok, failed=failed)


async def add_note(
    db: AsyncSession, ctx: RequestContext, app_id: uuid.UUID, body: str
) -> ApplicationNote:
    app = await _company_app(db, ctx, app_id)
    note = ApplicationNote(
        id=uuid7(),
        application_id=app.id,
        company_id=app.company_id,
        author_id=ctx.user_id,
        body=body,
    )
    db.add(note)
    await audit.record(
        db, ctx, "application.note_added", target_type="application", target_id=app.id
    )
    await db.commit()
    await db.refresh(note)
    return note


async def schedule_interview(
    db: AsyncSession, ctx: RequestContext, app_id: uuid.UUID, data: InterviewIn
) -> Interview:
    app = await _company_app(db, ctx, app_id, lock=True)
    if app.stage in TERMINAL_STAGES:
        raise conflict("application_closed", "This application is closed")
    rounds = await db.scalar(select(func.count()).where(Interview.application_id == app.id)) or 0
    iv = Interview(
        id=uuid7(),
        application_id=app.id,
        company_id=app.company_id,
        round=data.round or rounds + 1,
        kind=data.kind,
        scheduled_at=data.scheduled_at,
        duration_min=data.duration_min,
        location_or_link=data.location_or_link,
        created_by=ctx.user_id,
    )
    db.add(iv)
    await db.flush()
    if app.stage in (S.applied, S.screening, S.shortlisted):
        await transition(db, ctx, app.id, S.interviewing, notify=True, commit=False)
    user_id = await _candidate_user_id(db, app.candidate_id)
    if user_id:
        title = await db.scalar(select(Job.title).where(Job.id == app.job_id))
        await notify_user(
            db,
            user_id,
            "interview.scheduled",
            {
                "application_id": str(app.id),
                "job_title": title,
                "kind": data.kind.value,
                "scheduled_at": data.scheduled_at.isoformat(),
            },
        )
    await audit.record(db, ctx, "interview.scheduled", target_type="application", target_id=app.id)
    await db.commit()
    await db.refresh(iv)
    return iv


async def update_interview(
    db: AsyncSession, ctx: RequestContext, interview_id: uuid.UUID, data: InterviewUpdate
) -> Interview:
    iv = await db.scalar(
        select(Interview).where(
            Interview.id == interview_id, Interview.company_id == ctx.company_id
        )
    )
    if iv is None:
        raise not_found("Interview")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(iv, k, v)
    await audit.record(
        db,
        ctx,
        "interview.updated",
        target_type="interview",
        target_id=iv.id,
        metadata={"fields": sorted(data.model_dump(exclude_unset=True))},
    )
    await db.commit()
    await db.refresh(iv)
    return iv


async def upcoming_interviews(db: AsyncSession, ctx: RequestContext) -> list[InterviewOut]:
    rows = (
        await db.execute(
            select(Interview, Application, Job.title)
            .join(Application, Application.id == Interview.application_id)
            .join(Job, Job.id == Application.job_id)
            .where(
                Interview.company_id == ctx.company_id,
                Interview.status == InterviewStatus.scheduled,
                Interview.scheduled_at >= _now() - timedelta(hours=2),
            )
            .order_by(Interview.scheduled_at)
            .limit(100)
        )
    ).all()
    briefs = await _briefs(db, [a for _, a, _ in rows])
    return [_interview_out(iv, briefs[a.id].full_name, t) for iv, a, t in rows]


async def resume_for_company(
    db: AsyncSession, ctx: RequestContext, candidate_id: uuid.UUID, resume_id: uuid.UUID
) -> Resume:
    """RLS decides: the resume is attached to one of our applications, or we hold an active grant
    and it is the candidate's primary resume."""
    resume = await db.scalar(
        select(Resume).where(
            Resume.id == resume_id, Resume.candidate_id == candidate_id, Resume.deleted_at.is_(None)
        )
    )
    if resume is None:
        raise not_found("Resume")
    await audit.record(
        db,
        ctx,
        "candidate.resume_accessed",
        target_type="candidate",
        target_id=candidate_id,
        metadata={"resume_id": str(resume_id)},
    )
    await db.commit()
    return resume


# ------------------------------------------------------------------ analytics


def _median(values: list[float]) -> float | None:
    return round(statistics.median(values), 1) if values else None


async def funnel(
    db: AsyncSession,
    ctx: RequestContext,
    job_id: uuid.UUID | None,
    since: datetime | None,
    until: datetime | None,
) -> FunnelOut:
    stmt = select(Application).where(Application.company_id == ctx.company_id)
    if job_id:
        stmt = stmt.where(Application.job_id == job_id)
    if since:
        stmt = stmt.where(Application.created_at >= since)
    if until:
        stmt = stmt.where(Application.created_at < until)
    apps = list((await db.scalars(stmt)).all())
    ids = [a.id for a in apps]
    events: dict[uuid.UUID, list[ApplicationEvent]] = defaultdict(list)
    if ids:
        for e in (
            await db.scalars(
                select(ApplicationEvent)
                .where(ApplicationEvent.application_id.in_(ids))
                .order_by(ApplicationEvent.created_at)
            )
        ).all():
            events[e.application_id].append(e)

    order = {s: i for i, s in enumerate(FUNNEL)}
    reached: Counter[ApplicationStage] = Counter()
    durations: dict[ApplicationStage, list[float]] = defaultdict(list)
    for a in apps:
        evs = events.get(a.id, [])
        furthest = max((order[e.to_stage] for e in evs if e.to_stage in order), default=0)
        for s in FUNNEL[: furthest + 1]:
            reached[s] += 1
        for cur, nxt in itertools.pairwise(evs):
            if cur.to_stage in order:
                durations[cur.to_stage].append(
                    (nxt.created_at - cur.created_at).total_seconds() / 86400
                )
    stages, prev = [], None
    for s in FUNNEL:
        n = reached[s]
        stages.append(
            FunnelStage(
                stage=s,
                count=n,
                conversion_from_prev=round(n / prev, 3) if prev else None,
                median_days_in_stage=_median(durations[s]),
            )
        )
        prev = n
    return FunnelOut(
        stages=stages,
        rejected=sum(1 for a in apps if a.stage is S.rejected),
        withdrawn=sum(1 for a in apps if a.stage is S.withdrawn),
        rejection_reasons=dict(
            Counter(a.rejection_reason.value for a in apps if a.rejection_reason)
        ),
        sources=dict(Counter(a.source.value for a in apps)),
    )


async def overview(db: AsyncSession, ctx: RequestContext) -> OverviewOut:
    open_jobs = (
        await db.scalar(
            select(func.count()).where(
                Job.company_id == ctx.company_id, Job.status == JobStatus.published
            )
        )
        or 0
    )
    apps = list(
        (
            await db.scalars(select(Application).where(Application.company_id == ctx.company_id))
        ).all()
    )
    hires = [a for a in apps if a.stage is S.hired]
    days_to_hire = [(a.stage_changed_at - a.created_at).total_seconds() / 86400 for a in hires]
    today = date.today()
    start = today - timedelta(days=today.weekday() + 7 * 7)
    weeks: Counter[str] = Counter()
    for a in apps:
        d = a.created_at.date()
        if d >= start:
            weeks[(d - timedelta(days=d.weekday())).isoformat()] += 1
    return OverviewOut(
        open_jobs=open_jobs,
        total_applications=len(apps),
        active_pipeline=sum(1 for a in apps if a.stage not in TERMINAL_STAGES),
        hires=len(hires),
        avg_days_to_hire=round(sum(days_to_hire) / len(days_to_hire), 1) if days_to_hire else None,
        applications_by_week=[
            WeekCount(
                week_start=(start + timedelta(weeks=i)).isoformat(),
                count=weeks.get((start + timedelta(weeks=i)).isoformat(), 0),
            )
            for i in range(8)
        ],
    )


async def job_stats(db: AsyncSession, ctx: RequestContext) -> list[JobStats]:
    jobs = (
        await db.scalars(
            select(Job)
            .where(Job.company_id == ctx.company_id, Job.status != JobStatus.archived)
            .order_by(Job.created_at.desc())
        )
    ).all()
    counts: dict[uuid.UUID, Counter[str]] = defaultdict(Counter)
    for jid, stage, n in (
        await db.execute(
            select(Application.job_id, Application.stage, func.count())
            .where(Application.company_id == ctx.company_id)
            .group_by(Application.job_id, Application.stage)
        )
    ).all():
        counts[jid][stage.value] = n
    return [
        JobStats(
            job_id=j.id,
            title=j.title,
            status=j.status.value,
            by_stage=dict(counts[j.id]),
            total=sum(counts[j.id].values()),
        )
        for j in jobs
    ]


async def application_counts(db: AsyncSession, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not job_ids:
        return {}
    return dict(
        (
            await db.execute(
                select(Application.job_id, func.count())
                .where(Application.job_id.in_(job_ids))
                .group_by(Application.job_id)
            )
        ).all()
    )


__all__ = ["ResumeStatus", "allowed_transitions"]
