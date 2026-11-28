import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.core.context import DB, CandidateContext, CurrentContext, RequestContext, require_company
from app.core.enums import ApplicationStage
from app.core.permissions import Permission as P
from app.core.rate_limit import enforce
from app.modules.applications import service
from app.modules.applications.schemas import (
    ApplyIn,
    BulkResult,
    BulkTransitionIn,
    CandidateApplicationOut,
    CompanyApplicationDetail,
    CompanyApplicationOut,
    CompanyContactOut,
    ContactRequestIn,
    ContactRequestOut,
    FunnelOut,
    GrantOut,
    InterviewIn,
    InterviewOut,
    InterviewUpdate,
    JobStats,
    MarkReadIn,
    NoteIn,
    NoteOut,
    NotificationOut,
    OverviewOut,
    TransitionIn,
    WithdrawIn,
)
from app.modules.candidates.service import resume_bytes

router = APIRouter(tags=["applications"])

AppViewerCtx = Annotated[RequestContext, Depends(require_company(P.application_view))]
TransitionCtx = Annotated[RequestContext, Depends(require_company(P.application_transition))]
NoteCtx = Annotated[RequestContext, Depends(require_company(P.application_note))]
InterviewCtx = Annotated[RequestContext, Depends(require_company(P.interview_manage))]
ContactCtx = Annotated[RequestContext, Depends(require_company(P.contact_request_send))]
ResumeCtx = Annotated[RequestContext, Depends(require_company(P.resume_view))]
AnalyticsCtx = Annotated[RequestContext, Depends(require_company(P.analytics_view))]


# ------------------------------------------------------------------ candidate


@router.post(
    "/applications", response_model=CandidateApplicationOut, status_code=status.HTTP_201_CREATED
)
async def apply(
    data: ApplyIn, request: Request, ctx: CandidateContext, db: DB
) -> CandidateApplicationOut:
    await enforce(request, "api", f"apply:{ctx.user_id}")
    app = await service.apply(db, ctx, data.job_id, data.resume_id, data.cover_letter)
    return (await service.candidate_applications(db, ctx, app.id))[0]


@router.get(
    "/candidates/me/applications", response_model=list[CandidateApplicationOut], tags=["candidates"]
)
async def my_applications(ctx: CandidateContext, db: DB) -> list[CandidateApplicationOut]:
    return await service.candidate_applications(db, ctx)


@router.get(
    "/candidates/me/applications/{application_id}",
    response_model=CandidateApplicationOut,
    tags=["candidates"],
)
async def my_application(
    application_id: uuid.UUID, ctx: CandidateContext, db: DB
) -> CandidateApplicationOut:
    return (await service.candidate_applications(db, ctx, application_id))[0]


@router.post(
    "/candidates/me/applications/{application_id}/withdraw",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["candidates"],
)
async def withdraw(
    application_id: uuid.UUID, data: WithdrawIn, ctx: CandidateContext, db: DB
) -> None:
    await service.withdraw(db, ctx, application_id, data.revoke_access)


@router.get(
    "/candidates/me/contact-requests", response_model=list[ContactRequestOut], tags=["candidates"]
)
async def my_contact_requests(ctx: CandidateContext, db: DB) -> list[ContactRequestOut]:
    return await service.candidate_contact_requests(db, ctx)


@router.post(
    "/candidates/me/contact-requests/{request_id}/{decision}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["candidates"],
)
async def respond(
    request_id: uuid.UUID, decision: Literal["accept", "decline"], ctx: CandidateContext, db: DB
) -> None:
    await service.respond_contact(db, ctx, request_id, decision == "accept")


@router.get("/candidates/me/access-grants", response_model=list[GrantOut], tags=["candidates"])
async def my_grants(ctx: CandidateContext, db: DB) -> list[GrantOut]:
    return await service.list_grants(db, ctx)


@router.delete(
    "/candidates/me/access-grants/{grant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["candidates"],
)
async def revoke_grant(grant_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    await service.revoke_grant(db, ctx, grant_id)


# ------------------------------------------------------------------ notifications (any user)


@router.get("/notifications", response_model=list[NotificationOut], tags=["notifications"])
async def notifications(
    ctx: CurrentContext, db: DB, unread: bool = False, limit: int = Query(default=30, ge=1, le=100)
) -> list[NotificationOut]:
    return [
        NotificationOut.model_validate(n, from_attributes=True)
        for n in await service.list_notifications(db, ctx, unread, limit)
    ]


@router.post("/notifications/read", status_code=status.HTTP_204_NO_CONTENT, tags=["notifications"])
async def mark_read(data: MarkReadIn, ctx: CurrentContext, db: DB) -> None:
    await service.mark_read(db, ctx, data.ids, data.all)


# ------------------------------------------------------------------ company


@router.get("/company/applications", response_model=list[CompanyApplicationOut])
async def company_applications(
    ctx: AppViewerCtx,
    db: DB,
    job_id: uuid.UUID | None = None,
    stage: ApplicationStage | None = None,
    sort: Literal["match", "recent"] = "recent",
) -> list[CompanyApplicationOut]:
    return await service.list_company_applications(db, ctx, job_id, stage, sort)


@router.get("/company/applications/{application_id}", response_model=CompanyApplicationDetail)
async def company_application(
    application_id: uuid.UUID, ctx: AppViewerCtx, db: DB
) -> CompanyApplicationDetail:
    return await service.company_application_detail(db, ctx, application_id)


@router.post(
    "/company/applications/{application_id}/transition", response_model=CompanyApplicationDetail
)
async def transition(
    application_id: uuid.UUID, data: TransitionIn, ctx: TransitionCtx, db: DB
) -> CompanyApplicationDetail:
    await service.transition(
        db,
        ctx,
        application_id,
        data.to_stage,
        data.reason_code,
        data.reason_text,
        data.notify_candidate,
    )
    return await service.company_application_detail(db, ctx, application_id)


@router.post("/company/applications/bulk-transition", response_model=BulkResult)
async def bulk_transition(data: BulkTransitionIn, ctx: TransitionCtx, db: DB) -> BulkResult:
    return await service.bulk_transition(
        db, ctx, data.application_ids, data.to_stage, data.reason_code, data.reason_text
    )


@router.post(
    "/company/applications/{application_id}/notes",
    response_model=NoteOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_note(application_id: uuid.UUID, data: NoteIn, ctx: NoteCtx, db: DB) -> NoteOut:
    note = await service.add_note(db, ctx, application_id, data.body)
    return NoteOut(
        id=note.id, body=note.body, author_name=ctx.user.full_name, created_at=note.created_at
    )


@router.post(
    "/company/applications/{application_id}/interviews",
    response_model=InterviewOut,
    status_code=status.HTTP_201_CREATED,
)
async def schedule_interview(
    application_id: uuid.UUID, data: InterviewIn, ctx: InterviewCtx, db: DB
) -> InterviewOut:
    return service._interview_out(await service.schedule_interview(db, ctx, application_id, data))


@router.patch("/company/interviews/{interview_id}", response_model=InterviewOut)
async def update_interview(
    interview_id: uuid.UUID, data: InterviewUpdate, ctx: InterviewCtx, db: DB
) -> InterviewOut:
    return service._interview_out(await service.update_interview(db, ctx, interview_id, data))


@router.get("/company/interviews", response_model=list[InterviewOut])
async def interviews(ctx: AppViewerCtx, db: DB) -> list[InterviewOut]:
    return await service.upcoming_interviews(db, ctx)


@router.post(
    "/company/candidates/{candidate_id}/contact-requests",
    response_model=CompanyContactOut,
    status_code=status.HTTP_201_CREATED,
)
async def contact(
    candidate_id: uuid.UUID, data: ContactRequestIn, request: Request, ctx: ContactCtx, db: DB
) -> CompanyContactOut:
    await enforce(request, "search", f"contact:{ctx.user_id}")
    req = await service.send_contact_request(db, ctx, candidate_id, data.job_id, data.message)
    return CompanyContactOut(
        id=req.id,
        candidate_id=req.candidate_id,
        job_title=None,
        message=req.message,
        status=req.status,
        created_at=req.created_at,
    )


@router.get("/company/contact-requests", response_model=list[CompanyContactOut])
async def company_contacts(ctx: ContactCtx, db: DB) -> list[CompanyContactOut]:
    return await service.company_contact_requests(db, ctx)


@router.get("/company/candidates/{candidate_id}/resumes/{resume_id}/file", response_class=Response)
async def candidate_resume(
    candidate_id: uuid.UUID, resume_id: uuid.UUID, ctx: ResumeCtx, db: DB
) -> Response:
    resume = await service.resume_for_company(db, ctx, candidate_id, resume_id)
    data = await resume_bytes(db, resume)
    return Response(
        content=data,
        media_type=resume.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{resume.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/company/analytics/overview", response_model=OverviewOut)
async def analytics_overview(ctx: AnalyticsCtx, db: DB) -> OverviewOut:
    return await service.overview(db, ctx)


@router.get("/company/analytics/funnel", response_model=FunnelOut)
async def analytics_funnel(
    ctx: AnalyticsCtx,
    db: DB,
    job_id: uuid.UUID | None = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
) -> FunnelOut:
    return await service.funnel(db, ctx, job_id, from_, to)


@router.get("/company/analytics/jobs", response_model=list[JobStats])
async def analytics_jobs(ctx: AnalyticsCtx, db: DB) -> list[JobStats]:
    return await service.job_stats(db, ctx)
