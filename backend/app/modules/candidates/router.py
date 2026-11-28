import uuid

from fastapi import APIRouter, File, Query, Request, Response, UploadFile, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.ai.schemas import PreferencePatch
from app.core.context import DB, CandidateContext, CurrentContext
from app.core.rate_limit import enforce
from app.modules.candidates import service
from app.modules.candidates.models import CandidateEducation, CandidateExperience
from app.modules.candidates.schemas import (
    ApplyResumeIn,
    ApplyResumeOut,
    BlockedCompany,
    BlockIn,
    CandidateSkillOut,
    ConsentIn,
    ConsentOut,
    DeleteAccountIn,
    EducationIn,
    EducationOut,
    ExperienceIn,
    ExperienceOut,
    Preferences,
    PreferenceTextIn,
    PrivacyIn,
    PrivacyOut,
    ProfileOut,
    ProfileUpdate,
    ResumeOut,
    SkillIn,
    SkillOut,
)
from app.modules.skills import service as skills

router = APIRouter(tags=["candidates"])


async def reembed(request: Request, ctx: CandidateContext) -> None:
    """Queue a re-embedding; the task skips work when the text hash is unchanged."""
    await request.app.state.tasks.enqueue(
        "embed_candidate", candidate_id=ctx.candidate_id, user_id=ctx.user_id
    )


ME = "/candidates/me"


@router.get("/skills", response_model=list[SkillOut], tags=["skills"])
async def search_skills(
    _: CurrentContext,
    db: DB,
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(10, ge=1, le=25),
) -> list[SkillOut]:
    return [SkillOut.model_validate(s) for s in await skills.search(db, q, limit)]


# ------------------------------------------------------------------ profile


@router.get(f"{ME}/profile", response_model=ProfileOut)
async def get_profile(ctx: CandidateContext, db: DB) -> ProfileOut:
    return await service.profile_out(db, ctx)


@router.patch(f"{ME}/profile", response_model=ProfileOut)
async def patch_profile(
    data: ProfileUpdate, request: Request, ctx: CandidateContext, db: DB
) -> ProfileOut:
    out = await service.update_profile(db, ctx, data)
    await reembed(request, ctx)
    return out


@router.get(f"{ME}/experiences", response_model=list[ExperienceOut])
async def list_experiences(ctx: CandidateContext, db: DB) -> list[ExperienceOut]:
    return [ExperienceOut.model_validate(e) for e in await service.list_experiences(db, ctx)]


@router.post(f"{ME}/experiences", response_model=ExperienceOut, status_code=status.HTTP_201_CREATED)
async def create_experience(
    data: ExperienceIn, request: Request, ctx: CandidateContext, db: DB
) -> ExperienceOut:
    out = ExperienceOut.model_validate(await service.create_experience(db, ctx, data))
    await reembed(request, ctx)
    return out


@router.put(f"{ME}/experiences/{{experience_id}}", response_model=ExperienceOut)
async def update_experience(
    experience_id: uuid.UUID, data: ExperienceIn, ctx: CandidateContext, db: DB
) -> ExperienceOut:
    return ExperienceOut.model_validate(
        await service.update_experience(db, ctx, experience_id, data)
    )


@router.delete(f"{ME}/experiences/{{experience_id}}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_experience(experience_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    await service.delete_owned(db, ctx, CandidateExperience, experience_id)


@router.get(f"{ME}/educations", response_model=list[EducationOut])
async def list_educations(ctx: CandidateContext, db: DB) -> list[EducationOut]:
    return [EducationOut.model_validate(e) for e in await service.list_educations(db, ctx)]


@router.post(f"{ME}/educations", response_model=EducationOut, status_code=status.HTTP_201_CREATED)
async def create_education(data: EducationIn, ctx: CandidateContext, db: DB) -> EducationOut:
    return EducationOut.model_validate(await service.create_education(db, ctx, data))


@router.put(f"{ME}/educations/{{education_id}}", response_model=EducationOut)
async def update_education(
    education_id: uuid.UUID, data: EducationIn, ctx: CandidateContext, db: DB
) -> EducationOut:
    return EducationOut.model_validate(await service.update_education(db, ctx, education_id, data))


@router.delete(f"{ME}/educations/{{education_id}}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_education(education_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    await service.delete_owned(db, ctx, CandidateEducation, education_id)


@router.get(f"{ME}/skills", response_model=list[CandidateSkillOut])
async def get_skills(ctx: CandidateContext, db: DB) -> list[CandidateSkillOut]:
    assert ctx.candidate_id is not None
    return await service.list_skills(db, ctx.candidate_id)


@router.put(f"{ME}/skills", response_model=list[CandidateSkillOut])
async def put_skills(
    data: list[SkillIn], request: Request, ctx: CandidateContext, db: DB
) -> list[CandidateSkillOut]:
    out = await service.replace_skills(db, ctx, data)
    await reembed(request, ctx)
    return out


@router.get(f"{ME}/preferences", response_model=Preferences)
async def get_preferences(ctx: CandidateContext, db: DB) -> Preferences:
    return await service.get_preferences(db, ctx)


@router.put(f"{ME}/preferences", response_model=Preferences)
async def put_preferences(
    data: Preferences, request: Request, ctx: CandidateContext, db: DB
) -> Preferences:
    out = await service.put_preferences(db, ctx, data)
    await reembed(request, ctx)
    return out


# ------------------------------------------------------------------ privacy


@router.get(f"{ME}/privacy", response_model=PrivacyOut)
async def get_privacy(ctx: CandidateContext, db: DB) -> PrivacyOut:
    p = await service.get_profile_row(db, ctx)
    return PrivacyOut(
        visibility=p.visibility,
        job_search_status=p.job_search_status,
        share_salary_on_apply=p.share_salary_on_apply,
    )


@router.put(f"{ME}/privacy", response_model=PrivacyOut)
async def put_privacy(data: PrivacyIn, ctx: CandidateContext, db: DB) -> PrivacyOut:
    p = await service.update_privacy(db, ctx, data)
    return PrivacyOut(
        visibility=p.visibility,
        job_search_status=p.job_search_status,
        share_salary_on_apply=p.share_salary_on_apply,
    )


@router.get(f"{ME}/consents", response_model=list[ConsentOut])
async def get_consents(ctx: CandidateContext, db: DB) -> list[ConsentOut]:
    return await service.list_consents(db, ctx)


@router.post(f"{ME}/consents", response_model=list[ConsentOut])
async def post_consent(data: ConsentIn, ctx: CandidateContext, db: DB) -> list[ConsentOut]:
    await service.record_consent(db, ctx, data.consent_type, data.granted)
    return await service.list_consents(db, ctx)


@router.get(f"{ME}/blocked-companies", response_model=list[BlockedCompany])
async def get_blocks(ctx: CandidateContext, db: DB) -> list[BlockedCompany]:
    return await service.list_blocks(db, ctx)


@router.post(f"{ME}/blocked-companies", response_model=list[BlockedCompany])
async def add_block(data: BlockIn, ctx: CandidateContext, db: DB) -> list[BlockedCompany]:
    return await service.block_company(db, ctx, data.company_slug)


@router.delete(f"{ME}/blocked-companies/{{company_id}}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_block(company_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    await service.unblock_company(db, ctx, company_id)


# ------------------------------------------------------------------ resumes


@router.get(f"{ME}/resumes", response_model=list[ResumeOut])
async def list_resumes(ctx: CandidateContext, db: DB) -> list[ResumeOut]:
    return [ResumeOut.model_validate(r) for r in await service.list_resumes(db, ctx)]


@router.post(f"{ME}/resumes", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    request: Request, ctx: CandidateContext, db: DB, file: UploadFile = File(...)
) -> ResumeOut:
    await enforce(request, "upload", str(ctx.user_id))
    data = await file.read(service.MAX_RESUME_BYTES + 1)
    resume = await service.upload_resume(db, ctx, file.filename, data)
    await request.app.state.tasks.enqueue(
        "parse_resume", resume_id=resume.id, candidate_id=ctx.candidate_id, user_id=ctx.user_id
    )
    await db.refresh(resume)
    return ResumeOut.model_validate(resume)


@router.get(f"{ME}/resumes/{{resume_id}}", response_model=ResumeOut)
async def get_resume(resume_id: uuid.UUID, ctx: CandidateContext, db: DB) -> ResumeOut:
    return ResumeOut.model_validate(await service.get_resume(db, ctx, resume_id))


@router.post(f"{ME}/resumes/{{resume_id}}/reparse", response_model=ResumeOut)
async def reparse_resume(
    resume_id: uuid.UUID, request: Request, ctx: CandidateContext, db: DB
) -> ResumeOut:
    await enforce(request, "ai", str(ctx.user_id))
    resume = await service.get_resume(db, ctx, resume_id)
    await request.app.state.tasks.enqueue(
        "parse_resume", resume_id=resume.id, candidate_id=ctx.candidate_id, user_id=ctx.user_id
    )
    await db.refresh(resume)
    return ResumeOut.model_validate(resume)


@router.post(f"{ME}/resumes/{{resume_id}}/apply", response_model=ApplyResumeOut)
async def apply_resume(
    resume_id: uuid.UUID, data: ApplyResumeIn, request: Request, ctx: CandidateContext, db: DB
) -> ApplyResumeOut:
    out = await service.apply_parsed_resume(
        db, ctx, resume_id, list(data.sections), data.overwrite_profile
    )
    await reembed(request, ctx)
    return ApplyResumeOut(**out)


@router.post(f"{ME}/preferences/extract", response_model=PreferencePatch)
async def extract_preferences(
    data: PreferenceTextIn, request: Request, ctx: CandidateContext, db: DB
) -> PreferencePatch:
    """Proposal only: nothing is saved until the candidate confirms with PUT /preferences."""
    from app.ai import service as ai
    from app.core.enums import ConsentType

    await enforce(request, "ai", str(ctx.user_id))
    allow = await service.has_consent(db, ctx.user_id, ConsentType.ai_processing)
    patch, _ = await ai.extract_preferences(db, data.text, allow_llm=allow, user_id=ctx.user_id)
    await db.commit()
    return patch


@router.post(f"{ME}/resumes/{{resume_id}}/primary", status_code=status.HTTP_204_NO_CONTENT)
async def make_primary(resume_id: uuid.UUID, ctx: CandidateContext, db: DB) -> None:
    await service.set_primary(db, ctx, resume_id)


@router.delete(f"{ME}/resumes/{{resume_id}}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: uuid.UUID, ctx: CandidateContext, db: DB, force: bool = False
) -> None:
    await service.delete_resume(db, ctx, resume_id, force)


@router.get(f"{ME}/resumes/{{resume_id}}/file", response_class=Response)
async def download_resume(resume_id: uuid.UUID, ctx: CandidateContext, db: DB) -> Response:
    resume = await service.get_resume(db, ctx, resume_id)
    data = await service.resume_bytes(db, resume)
    return Response(
        content=data,
        media_type=resume.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{resume.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


# ------------------------------------------------------------------ account


@router.get(f"{ME}/export")
async def export(ctx: CandidateContext, db: DB) -> JSONResponse:
    data = await service.export_data(db, ctx)
    return JSONResponse(
        jsonable_encoder(data),
        headers={"Content-Disposition": 'attachment; filename="careerpilot-export.json"'},
    )


@router.post(f"{ME}/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    data: DeleteAccountIn, response: Response, ctx: CandidateContext, db: DB
) -> None:
    await service.delete_account(db, ctx, data.password)
    for name in ("cp_access", "cp_refresh", "cp_csrf"):
        response.delete_cookie(name, path="/")
