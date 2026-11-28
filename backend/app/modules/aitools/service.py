"""Loads exactly the data each AI feature may use, under the caller's RLS context, and
hands it to ``app.ai.copilot``. Consent decides whether the provider may see it."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import copilot
from app.core.context import RequestContext
from app.core.errors import not_found
from app.modules.aitools.schemas import (
    BriefOut,
    DraftOut,
    ExplanationOut,
    QuestionsOut,
    TailoringOut,
)
from app.modules.applications import service as apps
from app.modules.applications.models import Application
from app.modules.companies.service import get_company
from app.modules.jobs import service as jobs
from app.modules.matching import engine
from app.modules.matching import service as matching
from app.modules.matching.engine import Match
from app.modules.matching.features import load_candidates, load_jobs

# ------------------------------------------------------------------ data loading


async def _public_job(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID) -> dict[str, Any]:
    d = await jobs.public_job(db, job_id, ctx.candidate_id)
    out = d.model_dump(mode="json")
    out["company_name"] = d.company.name
    return out


async def _company_job(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID) -> dict[str, Any]:
    job = await jobs._company_job(db, ctx, job_id)
    out = (await jobs.company_job_out(db, job)).model_dump(mode="json")
    out["company_name"] = (await get_company(db, ctx)).name
    return out


async def _own_match(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID) -> Match:
    c = await matching.own_features(db, ctx)
    js = await load_jobs(db, [job_id])
    if job_id not in js:
        raise not_found("Job")
    return engine.score(c, js[job_id], "candidate_to_job")


async def _company_match(
    db: AsyncSession, job_id: uuid.UUID, candidate_id: uuid.UUID
) -> Match | None:
    js = await load_jobs(db, [job_id])
    cs = await load_candidates(db, [candidate_id])
    if job_id not in js or candidate_id not in cs:
        return None
    j = js[job_id]
    j.published = True  # recruiters may look at matches for draft jobs too
    return engine.score(cs[candidate_id], j, "company_to_candidate")


# ------------------------------------------------------------------ candidate


async def candidate_explanation(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID
) -> ExplanationOut:
    assert ctx.candidate_id is not None
    job = await _public_job(db, ctx, job_id)
    m = await _own_match(db, ctx, job_id)
    g = await copilot.explain_match(
        db,
        m=m,
        job_title=job["title"],
        audience="candidate",
        allow_llm=await copilot.candidate_ai_ok(db, ctx.candidate_id),
        user_id=ctx.user_id,
        company_id=None,
        subject=("job", job_id),
    )
    await db.commit()
    return ExplanationOut(**g.value.model_dump(), provider=g.provider, score=m.score, band=m.band)


async def candidate_draft(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID, kind: copilot.DraftKind
) -> DraftOut:
    assert ctx.candidate_id is not None
    job = await _public_job(db, ctx, job_id)
    m = await _own_match(db, ctx, job_id)
    g = await copilot.draft_for_job(
        db,
        kind=kind,
        snapshot=await apps._snapshot(db, ctx),
        job=job,
        m=m,
        allow_llm=await copilot.candidate_ai_ok(db, ctx.candidate_id),
        user_id=ctx.user_id,
    )
    await db.commit()
    return DraftOut(kind=kind, text=g.value, provider=g.provider, warnings=g.warnings)


async def candidate_tailoring(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID
) -> TailoringOut:
    assert ctx.candidate_id is not None
    job = await _public_job(db, ctx, job_id)
    m = await _own_match(db, ctx, job_id)
    g = await copilot.tailor_resume(
        db,
        snapshot=await apps._snapshot(db, ctx),
        job=job,
        m=m,
        allow_llm=await copilot.candidate_ai_ok(db, ctx.candidate_id),
        user_id=ctx.user_id,
    )
    await db.commit()
    return TailoringOut(**g.value.model_dump(), provider=g.provider)


# ------------------------------------------------------------------ company


async def company_explanation(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID, candidate_id: uuid.UUID
) -> ExplanationOut:
    assert ctx.company_id is not None
    job = await _company_job(db, ctx, job_id)
    m = await _company_match(db, job_id, candidate_id)
    if m is None:
        raise not_found("Candidate")
    g = await copilot.explain_match(
        db,
        m=m,
        job_title=job["title"],
        audience="recruiter",
        allow_llm=await copilot.candidate_ai_ok(db, candidate_id),
        user_id=ctx.user_id,
        company_id=ctx.company_id,
        subject=("candidate", candidate_id),
    )
    await db.commit()
    return ExplanationOut(**g.value.model_dump(), provider=g.provider, score=m.score, band=m.band)


async def _application_inputs(
    db: AsyncSession, ctx: RequestContext, application_id: uuid.UUID
) -> tuple[Application, dict[str, Any], Match | None, bool]:
    app = await apps._company_app(db, ctx, application_id)
    if app.candidate_id is None:  # the candidate deleted their account
        raise not_found("Application")
    job = await _company_job(db, ctx, app.job_id)
    m = await _company_match(db, app.job_id, app.candidate_id)
    allow = await copilot.candidate_ai_ok(db, app.candidate_id)
    return app, job, m, allow


async def application_brief(
    db: AsyncSession, ctx: RequestContext, application_id: uuid.UUID
) -> BriefOut:
    assert ctx.company_id is not None
    app, job, m, allow = await _application_inputs(db, ctx, application_id)
    g = await copilot.application_brief(
        db,
        snapshot=app.profile_snapshot or {},
        job=job,
        m=m,
        note=app.cover_letter,
        allow_llm=allow,
        user_id=ctx.user_id,
        company_id=ctx.company_id,
        application_id=application_id,
    )
    await db.commit()
    return BriefOut(**g.value.model_dump(), provider=g.provider)


async def interview_questions(
    db: AsyncSession, ctx: RequestContext, application_id: uuid.UUID
) -> QuestionsOut:
    assert ctx.company_id is not None
    app, job, m, allow = await _application_inputs(db, ctx, application_id)
    g = await copilot.interview_questions(
        db,
        snapshot=app.profile_snapshot or {},
        job=job,
        m=m,
        allow_llm=allow,
        user_id=ctx.user_id,
        company_id=ctx.company_id,
        application_id=application_id,
    )
    await db.commit()
    return QuestionsOut(questions=g.value.questions, provider=g.provider)


async def outreach_draft(
    db: AsyncSession, ctx: RequestContext, candidate_id: uuid.UUID, job_id: uuid.UUID
) -> tuple[str, str]:
    assert ctx.company_id is not None
    cards = await matching._talent_cards(db, [candidate_id])
    if candidate_id not in cards:
        raise not_found("Candidate")
    job = await _company_job(db, ctx, job_id)
    m = await _company_match(db, job_id, candidate_id)
    g = await copilot.outreach_draft(
        db,
        card=cards[candidate_id].model_dump(mode="json"),
        job=job,
        m=m,
        allow_llm=await copilot.candidate_ai_ok(db, candidate_id),
        user_id=ctx.user_id,
        company_id=ctx.company_id,
        candidate_id=candidate_id,
    )
    await db.commit()
    return str(g.value), g.provider
