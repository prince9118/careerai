"""AI writing and explanation endpoints. All are POST (they cost tokens and write an
``ai_runs`` row), CSRF-protected, and share the per-user "ai" rate-limit tier."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.context import DB, CandidateContext, RequestContext, require_company
from app.core.permissions import Permission as P
from app.core.rate_limit import enforce
from app.modules.aitools import service
from app.modules.aitools.schemas import (
    BriefOut,
    DraftIn,
    DraftOut,
    ExplanationOut,
    OutreachIn,
    OutreachOut,
    QuestionsOut,
    TailoringOut,
)

router = APIRouter(tags=["ai-tools"])

MatchViewerCtx = Annotated[RequestContext, Depends(require_company(P.talent_recommendations))]
AppViewerCtx = Annotated[RequestContext, Depends(require_company(P.application_view))]
InterviewerCtx = Annotated[RequestContext, Depends(require_company(P.interview_manage))]
ContacterCtx = Annotated[RequestContext, Depends(require_company(P.contact_request_send))]


# ------------------------------------------------------------------ candidate


@router.post("/candidates/me/jobs/{job_id}/match-explanation", response_model=ExplanationOut)
async def candidate_explanation(
    job_id: uuid.UUID, request: Request, ctx: CandidateContext, db: DB
) -> ExplanationOut:
    await enforce(request, "ai", str(ctx.user_id))
    return await service.candidate_explanation(db, ctx, job_id)


@router.post("/candidates/me/jobs/{job_id}/draft", response_model=DraftOut)
async def candidate_draft(
    job_id: uuid.UUID, data: DraftIn, request: Request, ctx: CandidateContext, db: DB
) -> DraftOut:
    await enforce(request, "ai", str(ctx.user_id))
    return await service.candidate_draft(db, ctx, job_id, data.kind)


@router.post("/candidates/me/jobs/{job_id}/resume-tailoring", response_model=TailoringOut)
async def candidate_tailoring(
    job_id: uuid.UUID, request: Request, ctx: CandidateContext, db: DB
) -> TailoringOut:
    await enforce(request, "ai", str(ctx.user_id))
    return await service.candidate_tailoring(db, ctx, job_id)


# ------------------------------------------------------------------ company


@router.post(
    "/company/jobs/{job_id}/candidates/{candidate_id}/match-explanation",
    response_model=ExplanationOut,
)
async def company_explanation(
    job_id: uuid.UUID, candidate_id: uuid.UUID, request: Request, ctx: MatchViewerCtx, db: DB
) -> ExplanationOut:
    await enforce(request, "ai", str(ctx.user_id))
    return await service.company_explanation(db, ctx, job_id, candidate_id)


@router.post("/company/applications/{application_id}/ai-brief", response_model=BriefOut)
async def application_brief(
    application_id: uuid.UUID, request: Request, ctx: AppViewerCtx, db: DB
) -> BriefOut:
    await enforce(request, "ai", str(ctx.user_id))
    return await service.application_brief(db, ctx, application_id)


@router.post(
    "/company/applications/{application_id}/interview-questions", response_model=QuestionsOut
)
async def interview_questions(
    application_id: uuid.UUID, request: Request, ctx: InterviewerCtx, db: DB
) -> QuestionsOut:
    await enforce(request, "ai", str(ctx.user_id))
    return await service.interview_questions(db, ctx, application_id)


@router.post("/company/candidates/{candidate_id}/outreach-draft", response_model=OutreachOut)
async def outreach_draft(
    candidate_id: uuid.UUID, data: OutreachIn, request: Request, ctx: ContacterCtx, db: DB
) -> OutreachOut:
    await enforce(request, "ai", str(ctx.user_id))
    message, provider = await service.outreach_draft(db, ctx, candidate_id, data.job_id)
    return OutreachOut(message=message, provider=provider)
