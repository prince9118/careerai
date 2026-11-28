import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.context import DB, CandidateContext, RequestContext, optional_context, require_company
from app.core.enums import EmploymentType, JobStatus, Seniority, WorkMode
from app.core.errors import AppError
from app.core.pagination import Page
from app.core.permissions import Permission as P
from app.core.rate_limit import enforce
from app.modules.jobs import service
from app.modules.jobs.counts import application_counts
from app.modules.jobs.schemas import (
    CompanyJobOut,
    GenerateDescriptionIn,
    GenerateDescriptionOut,
    JobCard,
    JobDetail,
    JobIn,
    JobUpdate,
    RequirementsIn,
)

router = APIRouter(tags=["jobs"])

ViewerCtx = Annotated[RequestContext, Depends(require_company(P.company_view))]
CreatorCtx = Annotated[RequestContext, Depends(require_company(P.job_create))]
EditorCtx = Annotated[RequestContext, Depends(require_company(P.job_update))]
PublisherCtx = Annotated[RequestContext, Depends(require_company(P.job_publish))]
CloserCtx = Annotated[RequestContext, Depends(require_company(P.job_close))]
ArchiverCtx = Annotated[RequestContext, Depends(require_company(P.job_archive))]
DeleterCtx = Annotated[RequestContext, Depends(require_company(P.job_delete_draft))]
MaybeCtx = Annotated[RequestContext | None, Depends(optional_context)]
GeneratorCtx = Annotated[RequestContext, Depends(require_company(P.job_ai_generate))]
ExtractorCtx = Annotated[RequestContext, Depends(require_company(P.job_ai_extract))]


# ------------------------------------------------------------------ company


@router.get("/company/jobs", response_model=list[CompanyJobOut])
async def list_jobs(
    ctx: ViewerCtx,
    db: DB,
    status_: Annotated[JobStatus | None, Query(alias="status")] = None,
    q: str | None = Query(default=None, max_length=100),
) -> list[CompanyJobOut]:
    jobs = await service.list_company_jobs(db, ctx, status_, q)
    counts = await application_counts(db, [j.id for j in jobs])
    return [await service.company_job_out(db, j, counts.get(j.id, 0)) for j in jobs]


@router.post("/company/jobs/generate-description", response_model=GenerateDescriptionOut)
async def generate_description(
    data: GenerateDescriptionIn, request: Request, ctx: GeneratorCtx, db: DB
) -> GenerateDescriptionOut:
    from app.ai import service as ai
    from app.modules.companies.service import get_company

    await enforce(request, "ai", str(ctx.user_id))
    company = await get_company(db, ctx)
    assert ctx.company_id is not None
    md, provider = await ai.generate_description(
        db,
        title=data.title,
        company=company.name,
        brief=data.brief,
        skills=data.skills,
        work_mode=data.work_mode,
        seniority=data.seniority,
        user_id=ctx.user_id,
        company_id=ctx.company_id,
    )
    await db.commit()
    return GenerateDescriptionOut(description_md=md, provider=provider)


@router.post("/company/jobs/{job_id}/extract-requirements", response_model=CompanyJobOut)
async def extract_requirements(
    job_id: uuid.UUID, request: Request, ctx: ExtractorCtx, db: DB
) -> CompanyJobOut:
    """Stores a proposal on the job; requirements change only when the recruiter confirms."""
    from app.ai import service as ai

    await enforce(request, "ai", str(ctx.user_id))
    job = await service._company_job(db, ctx, job_id, lock=True)
    if len(job.description_md.strip()) < 30:
        raise AppError(409, "description_required", "Write the job description first")
    assert ctx.company_id is not None
    proposal, provider = await ai.extract_requirements(
        db,
        title=job.title,
        description=job.description_md,
        user_id=ctx.user_id,
        company_id=ctx.company_id,
        job_id=job.id,
    )
    job.requirements_proposal = {**proposal.model_dump(mode="json"), "_provider": provider}
    await db.commit()
    await db.refresh(job)
    return await service.company_job_out(db, job)


@router.post("/company/jobs", response_model=CompanyJobOut, status_code=status.HTTP_201_CREATED)
async def create_job(data: JobIn, ctx: CreatorCtx, db: DB) -> CompanyJobOut:
    return await service.company_job_out(db, await service.create_job(db, ctx, data))


@router.get("/company/jobs/{job_id}", response_model=CompanyJobOut)
async def get_job(job_id: uuid.UUID, ctx: ViewerCtx, db: DB) -> CompanyJobOut:
    job = await service._company_job(db, ctx, job_id)
    counts = await application_counts(db, [job.id])
    return await service.company_job_out(db, job, counts.get(job.id, 0))


@router.patch("/company/jobs/{job_id}", response_model=CompanyJobOut)
async def update_job(
    job_id: uuid.UUID, data: JobUpdate, request: Request, ctx: EditorCtx, db: DB
) -> CompanyJobOut:
    job = await service.update_job(db, ctx, job_id, data)
    await request.app.state.tasks.enqueue("embed_job", job_id=job.id, company_id=job.company_id)
    return await service.company_job_out(db, job)


@router.put("/company/jobs/{job_id}/requirements", response_model=CompanyJobOut)
async def set_requirements(
    job_id: uuid.UUID, data: RequirementsIn, request: Request, ctx: EditorCtx, db: DB
) -> CompanyJobOut:
    job = await service.set_requirements(db, ctx, job_id, data.skills)
    await request.app.state.tasks.enqueue("embed_job", job_id=job.id, company_id=job.company_id)
    return await service.company_job_out(db, job)


async def _transition(
    request: Request,
    db: DB,
    ctx: RequestContext,
    job_id: uuid.UUID,
    action: Literal["publish", "close", "archive"],
) -> CompanyJobOut:
    job = await service.transition(db, ctx, job_id, action)
    if action == "publish":
        await request.app.state.tasks.enqueue("embed_job", job_id=job.id, company_id=job.company_id)
    return await service.company_job_out(db, job)


@router.post("/company/jobs/{job_id}/publish", response_model=CompanyJobOut)
async def publish(job_id: uuid.UUID, request: Request, ctx: PublisherCtx, db: DB) -> CompanyJobOut:
    return await _transition(request, db, ctx, job_id, "publish")


@router.post("/company/jobs/{job_id}/close", response_model=CompanyJobOut)
async def close(job_id: uuid.UUID, request: Request, ctx: CloserCtx, db: DB) -> CompanyJobOut:
    return await _transition(request, db, ctx, job_id, "close")


@router.post("/company/jobs/{job_id}/archive", response_model=CompanyJobOut)
async def archive(job_id: uuid.UUID, request: Request, ctx: ArchiverCtx, db: DB) -> CompanyJobOut:
    return await _transition(request, db, ctx, job_id, "archive")


@router.delete("/company/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_draft(job_id: uuid.UUID, ctx: DeleterCtx, db: DB) -> None:
    await service.delete_draft(db, ctx, job_id)


# ------------------------------------------------------------------ public & candidate


@router.get("/jobs", response_model=Page[JobCard])
async def search_jobs(
    db: DB,
    ctx: MaybeCtx,
    q: str | None = Query(default=None, max_length=200),
    work_mode: WorkMode | None = None,
    country: str | None = Query(default=None, pattern=r"^[A-Za-z]{2}$"),
    employment_type: EmploymentType | None = None,
    seniority: Seniority | None = None,
    company: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> Page[JobCard]:
    if q and q.strip() and not cursor:
        hits = await service.hybrid_search(
            db,
            q.strip(),
            candidate_id=ctx.candidate_id if ctx else None,
            filters={
                "work_mode": work_mode,
                "country": country,
                "employment_type": employment_type,
                "seniority": seniority,
                "company_slug": company,
            },
            limit=limit,
        )
        return Page[JobCard](items=hits, next_cursor=None)
    items, nxt = await service.search_public(
        db,
        candidate_id=ctx.candidate_id if ctx else None,
        q=q,
        work_mode=work_mode,
        country=country,
        employment_type=employment_type,
        seniority=seniority,
        company_slug=company,
        limit=limit,
        cursor=cursor,
    )
    return Page[JobCard](items=items, next_cursor=nxt)


@router.get("/jobs/{job_id}", response_model=JobDetail)
async def get_public_job(job_id: uuid.UUID, db: DB, ctx: MaybeCtx) -> JobDetail:
    return await service.public_job(db, job_id, ctx.candidate_id if ctx else None)


@router.get("/candidates/me/saved-jobs", response_model=list[JobCard], tags=["candidates"])
async def list_saved(ctx: CandidateContext, db: DB) -> list[JobCard]:
    assert ctx.candidate_id is not None
    return await service.saved_jobs(db, ctx.candidate_id)


@router.put(
    "/candidates/me/saved-jobs/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["candidates"],
)
async def save(job_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    assert ctx.candidate_id is not None
    await service.save_job(db, ctx.candidate_id, job_id)


@router.delete(
    "/candidates/me/saved-jobs/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["candidates"],
)
async def unsave(job_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    assert ctx.candidate_id is not None
    await service.unsave_job(db, ctx.candidate_id, job_id)
