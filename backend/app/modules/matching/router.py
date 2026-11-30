import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.context import DB, CandidateContext, RequestContext, require_company
from app.core.permissions import Permission as P
from app.core.rate_limit import enforce
from app.modules.matching import service
from app.modules.matching.schemas import (
    CandidateMatch,
    CandidateView,
    MatchOut,
    Recommendation,
    SkillGapReport,
    TalentCard,
    TalentSearchIn,
)

router = APIRouter(tags=["matching"])

RecommenderCtx = Annotated[RequestContext, Depends(require_company(P.talent_recommendations))]
SearcherCtx = Annotated[RequestContext, Depends(require_company(P.talent_search))]
CardViewerCtx = Annotated[RequestContext, Depends(require_company(P.candidate_view_card))]


@router.get("/candidates/me/recommendations", response_model=list[Recommendation])
async def recommendations(
    request: Request,
    ctx: CandidateContext,
    db: DB,
    limit: int = Query(default=20, ge=1, le=50),
    rerank: bool = Query(default=False, description="Re-rank the top 20 with the LLM"),
) -> list[Recommendation]:
    if rerank:
        await enforce(request, "ai", str(ctx.user_id))
    return await service.recommend_jobs(db, ctx, limit, rerank=rerank)


@router.get("/candidates/me/recommendations/set-aside", response_model=list[Recommendation])
async def set_aside(
    ctx: CandidateContext, db: DB, limit: int = Query(default=50, ge=1, le=100)
) -> list[Recommendation]:
    """Jobs left out because they break one of your dealbreakers, with the rule each broke."""
    return await service.set_aside_jobs(db, ctx, limit)


@router.post(
    "/candidates/me/recommendations/{job_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT
)
async def dismiss(job_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    await service.dismiss(db, ctx, job_id)


@router.delete(
    "/candidates/me/recommendations/{job_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT
)
async def undismiss(job_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    await service.undismiss(db, ctx, job_id)


@router.get("/jobs/{job_id}/match", response_model=MatchOut)
async def match_for_job(job_id: uuid.UUID, ctx: CandidateContext, db: DB) -> MatchOut:
    return await service.match_for_job(db, ctx, job_id)


@router.get("/candidates/me/skill-gap", response_model=SkillGapReport)
async def skill_gap(
    ctx: CandidateContext,
    db: DB,
    job_id: uuid.UUID | None = None,
    target_title: str | None = Query(default=None, max_length=150),
) -> SkillGapReport:
    return await service.skill_gap(db, ctx, job_id, target_title)


@router.get("/company/jobs/{job_id}/recommended-candidates", response_model=list[CandidateMatch])
async def recommended_candidates(
    job_id: uuid.UUID,
    request: Request,
    ctx: RecommenderCtx,
    db: DB,
    limit: int = Query(default=20, ge=1, le=50),
    rerank: bool = Query(default=False, description="Re-rank the top 20 with the LLM"),
) -> list[CandidateMatch]:
    if rerank:
        await enforce(request, "ai", str(ctx.user_id))
    return await service.recommend_candidates(db, ctx, job_id, limit, rerank=rerank)


@router.post("/company/talent/search", response_model=list[TalentCard])
async def talent_search(
    data: TalentSearchIn, request: Request, ctx: SearcherCtx, db: DB
) -> list[TalentCard]:
    await enforce(request, "search", str(ctx.user_id))
    return await service.talent_search(db, ctx, data)


@router.get("/company/candidates/{candidate_id}", response_model=CandidateView)
async def candidate_view(candidate_id: uuid.UUID, ctx: CardViewerCtx, db: DB) -> CandidateView:
    return await service.candidate_view(db, ctx, candidate_id)
