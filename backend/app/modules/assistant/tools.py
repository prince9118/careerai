"""Agent tools: typed, permission-checked wrappers over the same services the REST API uses.

A tool never widens access: it runs with the caller's RequestContext, so row-level security,
redaction and permission checks apply exactly as they do for the user's own requests.
Write tools never execute from the model's turn: they produce a preview, and run only after
the user confirms the resulting pending action.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.enums import ApplicationStage
from app.core.errors import AppError
from app.core.permissions import Permission as P


@dataclass
class ToolResult:
    data: Any  # JSON sent back to the model
    summary: str  # one line for the UI ("Found 5 jobs")
    cards: list[dict[str, Any]] = field(default_factory=list)  # UI attachments


@dataclass
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    permission: P | None
    agent: Literal["career", "recruiter"]
    run: Callable[[AsyncSession, RequestContext, Any], Awaitable[ToolResult]]
    write: bool = False
    preview: Callable[[AsyncSession, RequestContext, Any], Awaitable[dict[str, Any]]] | None = None

    def schema(self) -> dict[str, Any]:
        params = self.args.model_json_schema()
        params.pop("title", None)
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": params},
        }


REGISTRY: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    REGISTRY[tool.name] = tool
    return tool


def tools_for(agent: str) -> list[Tool]:
    return [t for t in REGISTRY.values() if t.agent == agent]


# ====================================================================== career agent


class NoArgs(BaseModel):
    pass


class SearchJobsArgs(BaseModel):
    query: str = Field(min_length=1, max_length=200, description="What kind of job to look for")
    work_mode: Literal["remote", "hybrid", "onsite"] | None = None


class LimitArgs(BaseModel):
    limit: int = Field(default=5, ge=1, le=10)


class JobArgs(BaseModel):
    job_id: uuid.UUID


class SkillGapArgs(BaseModel):
    job_id: uuid.UUID | None = None
    target_title: str | None = Field(default=None, max_length=150)


class RememberArgs(BaseModel):
    fact: str = Field(
        min_length=3,
        max_length=300,
        description="A durable fact about the user's goals or preferences",
    )


class PreferencePatchArgs(BaseModel):
    work_modes: list[Literal["remote", "hybrid", "onsite"]] | None = None
    desired_titles: list[str] | None = Field(default=None, max_length=10)
    min_salary: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    employment_types: (
        list[Literal["full_time", "part_time", "contract", "internship", "temporary"]] | None
    ) = None
    industries_exclude: list[str] | None = Field(default=None, max_length=20)


class ApplyArgs(BaseModel):
    job_id: uuid.UUID
    cover_letter: str | None = Field(default=None, max_length=3000)


def _job_card(card: Any, match: Any | None = None) -> dict[str, Any]:
    out = {
        "type": "job",
        "id": str(card.id),
        "title": card.title,
        "company": card.company.name,
        "work_mode": card.work_mode.value if hasattr(card.work_mode, "value") else card.work_mode,
        "location": ", ".join(x for x in [card.location_city, card.location_country] if x),
    }
    if match is not None:
        out |= {
            "score": match.score,
            "band": match.band,
            "highlights": match.highlights[:3],
            "gaps": match.gaps[:3],
        }
    return out


async def _search_jobs(db: AsyncSession, ctx: RequestContext, a: SearchJobsArgs) -> ToolResult:
    from app.modules.jobs.service import hybrid_search

    cards = await hybrid_search(
        db, a.query, candidate_id=ctx.candidate_id, filters={"work_mode": a.work_mode}, limit=6
    )
    items = [_job_card(c) for c in cards]
    return ToolResult(items, f"Found {len(items)} job{'s' if len(items) != 1 else ''}", items)


async def _recommendations(db: AsyncSession, ctx: RequestContext, a: LimitArgs) -> ToolResult:
    from app.modules.matching.service import recommend_jobs

    recs = await recommend_jobs(db, ctx, a.limit)
    items = [_job_card(r.job, r.match) for r in recs]
    return ToolResult(items, f"{len(items)} recommended job{'s' if len(items) != 1 else ''}", items)


async def _explain(db: AsyncSession, ctx: RequestContext, a: JobArgs) -> ToolResult:
    from app.modules.jobs.service import public_job
    from app.modules.matching.service import match_for_job

    job = await public_job(db, a.job_id, ctx.candidate_id)
    m = await match_for_job(db, ctx, a.job_id)
    data = {
        "job": job.title,
        "company": job.company.name,
        "score": m.score,
        "band": m.band,
        "gated": m.gated,
        "highlights": m.highlights,
        "gaps": m.gaps,
    }
    return ToolResult(data, f"Explained match for {job.title}", [_job_card(job, m)])


async def _skill_gap(db: AsyncSession, ctx: RequestContext, a: SkillGapArgs) -> ToolResult:
    from app.modules.matching.service import skill_gap

    rep = await skill_gap(db, ctx, a.job_id, a.target_title)
    data = [
        {
            "skill": g.skill,
            "importance": g.importance,
            "jobs_improved": len(g.jobs_unlocked),
            "example": g.jobs_unlocked[0].title if g.jobs_unlocked else None,
        }
        for g in rep.gaps[:6]
    ]
    return ToolResult(data, f"{len(data)} skill gaps across {rep.jobs_considered} jobs")


async def _my_profile(db: AsyncSession, ctx: RequestContext, a: NoArgs) -> ToolResult:
    from app.modules.candidates.service import get_preferences, list_skills, profile_out

    p = await profile_out(db, ctx)
    assert ctx.candidate_id is not None
    skills = [s.name for s in await list_skills(db, ctx.candidate_id)]
    prefs = await get_preferences(db, ctx)
    data = {
        "headline": p.headline,
        "seniority": p.seniority,
        "years": p.total_years_experience,
        "skills": skills,
        "completeness": p.completeness,
        "missing": p.completeness_missing,
        "preferences": prefs.model_dump(mode="json", exclude_defaults=True),
    }
    return ToolResult(data, "Read your profile")


async def _my_applications(db: AsyncSession, ctx: RequestContext, a: NoArgs) -> ToolResult:
    from app.modules.applications.service import candidate_applications

    apps = await candidate_applications(db, ctx)
    data = [
        {
            "job": x.job.title,
            "company": x.job.company_name,
            "status": x.status,
            "upcoming_interviews": len(x.upcoming_interviews),
        }
        for x in apps
    ]
    return ToolResult(data, f"{len(data)} application{'s' if len(data) != 1 else ''}")


async def _remember(db: AsyncSession, ctx: RequestContext, a: RememberArgs) -> ToolResult:
    from app.modules.assistant.models import AgentMemory

    db.add(AgentMemory(user_id=ctx.user_id, agent_type=_agent(ctx), content=a.fact.strip()))
    await db.flush()
    return ToolResult({"saved": True}, "Saved to memory")


async def _preview_prefs(
    db: AsyncSession, ctx: RequestContext, a: PreferencePatchArgs
) -> dict[str, Any]:
    changes = a.model_dump(exclude_none=True)
    labels = {
        "work_modes": "Work mode",
        "desired_titles": "Titles",
        "min_salary": "Minimum salary",
        "salary_currency": "Currency",
        "employment_types": "Employment type",
        "industries_exclude": "Avoid industries",
    }
    return {
        "title": "Update your job preferences",
        "details": [
            f"{labels[k]}: {', '.join(v) if isinstance(v, list) else v}" for k, v in changes.items()
        ],
    }


async def _update_prefs(
    db: AsyncSession, ctx: RequestContext, a: PreferencePatchArgs
) -> ToolResult:
    from app.modules.candidates.schemas import Preferences
    from app.modules.candidates.service import get_preferences, put_preferences

    current = (await get_preferences(db, ctx)).model_dump()
    current.update(a.model_dump(exclude_none=True))
    saved = await put_preferences(db, ctx, Preferences.model_validate(current))
    return ToolResult(saved.model_dump(mode="json"), "Preferences updated")


async def _preview_apply(db: AsyncSession, ctx: RequestContext, a: ApplyArgs) -> dict[str, Any]:
    from app.modules.jobs.service import public_job

    job = await public_job(db, a.job_id, ctx.candidate_id)
    return {
        "title": f"Apply to {job.title} at {job.company.name}",
        "details": [
            f"Shares your full profile, contact details and primary resume with {job.company.name}",
            *([f"Note: {a.cover_letter[:120]}"] if a.cover_letter else []),
        ],
    }


async def _apply(db: AsyncSession, ctx: RequestContext, a: ApplyArgs) -> ToolResult:
    from app.modules.applications.service import apply

    app = await apply(db, ctx, a.job_id, None, a.cover_letter)
    return ToolResult({"application_id": str(app.id)}, "Application sent")


async def _preview_save(db: AsyncSession, ctx: RequestContext, a: JobArgs) -> dict[str, Any]:
    from app.modules.jobs.service import public_job

    job = await public_job(db, a.job_id, ctx.candidate_id)
    return {"title": f"Save {job.title} at {job.company.name}", "details": []}


async def _save(db: AsyncSession, ctx: RequestContext, a: JobArgs) -> ToolResult:
    from app.modules.jobs.service import save_job

    assert ctx.candidate_id is not None
    await save_job(db, ctx.candidate_id, a.job_id)
    return ToolResult({"saved": True}, "Job saved")


def _agent(ctx: RequestContext) -> str:
    return "career" if ctx.candidate_id else "recruiter"


C: Literal["career"] = "career"
register(
    Tool(
        "search_jobs",
        "Semantic search over published jobs.",
        SearchJobsArgs,
        P.jobs_browse,
        C,
        _search_jobs,
    )
)
register(
    Tool(
        "get_recommendations",
        "The user's top recommended jobs with match explanations.",
        LimitArgs,
        P.recommendations_view_own,
        C,
        _recommendations,
    )
)
register(
    Tool(
        "explain_match",
        "Explain how well the user matches one job.",
        JobArgs,
        P.recommendations_view_own,
        C,
        _explain,
    )
)
register(
    Tool(
        "skill_gap",
        "Skills that would most improve the user's matches.",
        SkillGapArgs,
        P.recommendations_view_own,
        C,
        _skill_gap,
    )
)
register(
    Tool(
        "get_my_profile",
        "Read the user's profile, skills and preferences.",
        NoArgs,
        P.profile_manage_own,
        C,
        _my_profile,
    )
)
register(
    Tool(
        "list_my_applications",
        "The user's applications and their status.",
        NoArgs,
        P.application_create,
        C,
        _my_applications,
    )
)
register(
    Tool(
        "remember",
        "Remember a durable fact about the user's goals for future conversations.",
        RememberArgs,
        P.assistant_career,
        C,
        _remember,
    )
)
register(
    Tool(
        "update_preferences",
        "Propose changes to the user's job preferences (user must confirm).",
        PreferencePatchArgs,
        P.preferences_manage_own,
        C,
        _update_prefs,
        write=True,
        preview=_preview_prefs,
    )
)
register(
    Tool(
        "save_job",
        "Propose saving a job (user must confirm).",
        JobArgs,
        P.jobs_save,
        C,
        _save,
        write=True,
        preview=_preview_save,
    )
)
register(
    Tool(
        "apply_to_job",
        "Propose applying to a job with the primary resume (user must confirm).",
        ApplyArgs,
        P.application_create,
        C,
        _apply,
        write=True,
        preview=_preview_apply,
    )
)


# ====================================================================== recruiter agent


class SearchCandidatesArgs(BaseModel):
    query: str | None = Field(default=None, max_length=300)
    skills: list[str] = Field(default_factory=list, max_length=10)
    job_id: uuid.UUID | None = None


class CandidateArgs(BaseModel):
    candidate_id: uuid.UUID


class OptionalJobArgs(BaseModel):
    job_id: uuid.UUID | None = None


class ApplicationsArgs(BaseModel):
    job_id: uuid.UUID | None = None
    stage: ApplicationStage | None = None


class OutreachArgs(BaseModel):
    candidate_id: uuid.UUID
    job_id: uuid.UUID | None = None


class ContactArgs(BaseModel):
    candidate_id: uuid.UUID
    job_id: uuid.UUID | None = None
    message: str = Field(min_length=10, max_length=2000)


class MoveArgs(BaseModel):
    application_id: uuid.UUID
    to_stage: ApplicationStage
    reason_code: (
        Literal["skills", "experience", "location", "compensation", "position_filled", "other"]
        | None
    ) = None


def _talent_card(card: Any, score: float | None = None, band: str | None = None) -> dict[str, Any]:
    out = {
        "type": "candidate",
        "id": str(card.candidate_id),
        "title": card.title,
        "years": card.total_years,
        "seniority": card.seniority.value if card.seniority else None,
        "skills": card.top_skills[:5],
        "country": card.country,
    }
    if score is not None:
        out |= {"score": score, "band": band}
    return out


async def _my_jobs(db: AsyncSession, ctx: RequestContext, a: NoArgs) -> ToolResult:
    from app.modules.jobs.service import list_company_jobs

    jobs = await list_company_jobs(db, ctx, None, None)
    data = [{"id": str(j.id), "title": j.title, "status": j.status.value} for j in jobs]
    return ToolResult(data, f"{len(data)} job{'s' if len(data) != 1 else ''}")


async def _rank(db: AsyncSession, ctx: RequestContext, a: JobArgs) -> ToolResult:
    from app.modules.matching.service import recommend_candidates

    recs = await recommend_candidates(db, ctx, a.job_id, 5)
    items = [
        _talent_card(r.candidate, r.match.score, r.match.band)
        | {"highlights": r.match.highlights[:3], "gaps": r.match.gaps[:3]}
        for r in recs
    ]
    return ToolResult(items, f"Ranked {len(items)} candidates", items)


async def _search_candidates(
    db: AsyncSession, ctx: RequestContext, a: SearchCandidatesArgs
) -> ToolResult:
    from app.modules.matching.schemas import TalentSearchIn
    from app.modules.matching.service import talent_search

    cards = await talent_search(
        db, ctx, TalentSearchIn(query=a.query, skills=a.skills, job_id=a.job_id, limit=6)
    )
    items = [
        _talent_card(c, c.match.score if c.match else None, c.match.band if c.match else None)
        for c in cards
    ]
    return ToolResult(items, f"Found {len(items)} candidates", items)


async def _get_candidate(db: AsyncSession, ctx: RequestContext, a: CandidateArgs) -> ToolResult:
    from app.modules.matching.service import candidate_view

    v = await candidate_view(db, ctx, a.candidate_id)
    data = v.model_dump(mode="json", exclude={"full"}) | {"access": v.access}
    if v.full is not None:  # granted: the recruiter could see this anyway
        data["name"] = v.full.full_name
    return ToolResult(data, f"Read candidate profile ({v.access})", [_talent_card(v)])


async def _pipeline(db: AsyncSession, ctx: RequestContext, a: OptionalJobArgs) -> ToolResult:
    from app.modules.applications.service import funnel

    f = await funnel(db, ctx, a.job_id, None, None)
    data = {
        "stages": {s.stage.value: s.count for s in f.stages},
        "rejected": f.rejected,
        "withdrawn": f.withdrawn,
    }
    return ToolResult(data, "Pipeline stats")


async def _list_apps(db: AsyncSession, ctx: RequestContext, a: ApplicationsArgs) -> ToolResult:
    from app.modules.applications.service import list_company_applications

    apps = await list_company_applications(db, ctx, a.job_id, a.stage, "match", limit=20)
    data = [
        {
            "application_id": str(x.id),
            "candidate": x.candidate.full_name,
            "job": x.job_title,
            "stage": x.stage.value,
            "match": x.match_score,
        }
        for x in apps
    ]
    return ToolResult(data, f"{len(data)} application{'s' if len(data) != 1 else ''}")


async def _outreach(db: AsyncSession, ctx: RequestContext, a: OutreachArgs) -> ToolResult:
    from sqlalchemy import select

    from app.modules.companies.models import Company
    from app.modules.matching.service import candidate_view

    if a.job_id is not None:
        from app.modules.aitools.service import outreach_draft

        draft, provider = await outreach_draft(db, ctx, a.candidate_id, a.job_id)
        return ToolResult({"draft": draft, "provider": provider}, "Drafted an outreach message")
    v = await candidate_view(db, ctx, a.candidate_id)
    company = await db.scalar(select(Company.name).where(Company.id == ctx.company_id))
    skills = ", ".join(v.top_skills[:3]) or "your background"
    draft = (
        f"Hi, I'm with {company}. Your experience as {v.title or 'an engineer'} with {skills} "
        "stood out. Would you be open to a short conversation?"
    )
    return ToolResult({"draft": draft, "provider": "offline"}, "Drafted an outreach message")


class ApplicationArgs(BaseModel):
    application_id: uuid.UUID


async def _brief(db: AsyncSession, ctx: RequestContext, a: ApplicationArgs) -> ToolResult:
    from app.modules.aitools.service import application_brief

    b = await application_brief(db, ctx, a.application_id)
    return ToolResult(b.model_dump(), "Summarised the application")


async def _questions(db: AsyncSession, ctx: RequestContext, a: ApplicationArgs) -> ToolResult:
    from app.modules.aitools.service import interview_questions

    q = await interview_questions(db, ctx, a.application_id)
    return ToolResult(q.model_dump(), f"Prepared {len(q.questions)} interview questions")


async def _preview_contact(db: AsyncSession, ctx: RequestContext, a: ContactArgs) -> dict[str, Any]:
    from app.modules.matching.service import candidate_view

    v = await candidate_view(db, ctx, a.candidate_id)
    return {
        "title": f"Send a contact request to {v.title or 'this candidate'} ({v.total_years} yrs)",
        "details": [f"Message: {a.message[:200]}"],
    }


async def _contact(db: AsyncSession, ctx: RequestContext, a: ContactArgs) -> ToolResult:
    from app.modules.applications.service import send_contact_request

    req = await send_contact_request(db, ctx, a.candidate_id, a.job_id, a.message)
    return ToolResult({"request_id": str(req.id)}, "Contact request sent")


async def _preview_move(db: AsyncSession, ctx: RequestContext, a: MoveArgs) -> dict[str, Any]:
    from app.modules.applications.service import _company_app, allowed_transitions

    app = await _company_app(db, ctx, a.application_id)
    if a.to_stage not in allowed_transitions(ctx, app.stage):
        raise AppError(
            409, "invalid_transition", f"Cannot move from {app.stage.value} to {a.to_stage.value}"
        )
    if a.to_stage is ApplicationStage.rejected and a.reason_code is None:
        raise AppError(422, "validation_error", "A rejection reason is required")
    name = (app.profile_snapshot or {}).get("full_name", "the candidate")
    return {
        "title": f"Move {name} from {app.stage.value} to {a.to_stage.value}",
        "details": ["The candidate will be notified of status changes they can see"],
    }


async def _move(db: AsyncSession, ctx: RequestContext, a: MoveArgs) -> ToolResult:
    from app.core.enums import ActorType, RejectionReason
    from app.modules.applications.service import transition

    await transition(
        db,
        ctx,
        a.application_id,
        a.to_stage,
        RejectionReason(a.reason_code) if a.reason_code else None,
        actor_type=ActorType.agent,
    )
    return ToolResult({"stage": a.to_stage.value}, f"Moved to {a.to_stage.value}")


class DraftArgs(BaseModel):
    job_id: uuid.UUID
    kind: Literal["application_note", "cover_letter"] = "application_note"


async def _draft(db: AsyncSession, ctx: RequestContext, a: DraftArgs) -> ToolResult:
    from app.modules.aitools.service import candidate_draft

    d = await candidate_draft(db, ctx, a.job_id, a.kind)
    label = "cover letter" if a.kind == "cover_letter" else "application note"
    return ToolResult(d.model_dump(), f"Drafted a {label}")


async def _tailor(db: AsyncSession, ctx: RequestContext, a: JobArgs) -> ToolResult:
    from app.modules.aitools.service import candidate_tailoring

    t = await candidate_tailoring(db, ctx, a.job_id)
    return ToolResult(t.model_dump(), f"{len(t.suggestions)} resume suggestions")


R: Literal["recruiter"] = "recruiter"
register(
    Tool(
        "list_my_jobs", "The company's jobs and their status.", NoArgs, P.company_view, R, _my_jobs
    )
)
register(
    Tool(
        "rank_candidates_for_job",
        "Top matching candidates for one of the company's jobs.",
        JobArgs,
        P.talent_recommendations,
        R,
        _rank,
    )
)
register(
    Tool(
        "search_candidates",
        "Search discoverable candidates by description and must-have skills.",
        SearchCandidatesArgs,
        P.talent_search,
        R,
        _search_candidates,
    )
)
register(
    Tool(
        "get_candidate",
        "A candidate's profile (anonymised unless they shared it with the company).",
        CandidateArgs,
        P.candidate_view_card,
        R,
        _get_candidate,
    )
)
register(
    Tool(
        "pipeline_stats",
        "Hiring funnel counts, optionally for one job.",
        OptionalJobArgs,
        P.analytics_view,
        R,
        _pipeline,
    )
)
register(
    Tool(
        "list_applications",
        "Applications, optionally filtered by job or stage, best match first.",
        ApplicationsArgs,
        P.application_view,
        R,
        _list_apps,
    )
)
register(
    Tool(
        "draft_outreach",
        "Draft (not send) an outreach message to a candidate.",
        OutreachArgs,
        P.contact_request_send,
        R,
        _outreach,
    )
)
register(
    Tool(
        "send_contact_request",
        "Propose sending a contact request (user must confirm).",
        ContactArgs,
        P.contact_request_send,
        R,
        _contact,
        write=True,
        preview=_preview_contact,
    )
)
register(
    Tool(
        "move_application_stage",
        "Propose moving an application to another stage (user must confirm).",
        MoveArgs,
        P.application_transition,
        R,
        _move,
        write=True,
        preview=_preview_move,
    )
)

register(
    Tool(
        "draft_application_text",
        "Draft (not send) an application note or cover letter for a job, from the user's "
        "real profile. Show it to the user to edit.",
        DraftArgs,
        P.application_create,
        "career",
        _draft,
    )
)
register(
    Tool(
        "resume_tailoring",
        "Suggestions for tailoring the user's resume to one job, plus skill gaps.",
        JobArgs,
        P.resume_manage_own,
        "career",
        _tailor,
    )
)
register(
    Tool(
        "brief_application",
        "An evidence-based summary of one application: strengths and concerns.",
        ApplicationArgs,
        P.application_view,
        R,
        _brief,
    )
)
register(
    Tool(
        "interview_questions",
        "Job-related interview questions for one application, targeting claimed skills and gaps.",
        ApplicationArgs,
        P.interview_manage,
        R,
        _questions,
    )
)
