"""LLM writing and explanation features for both portals.

Each function tries the provider when one is configured *and* the candidate whose data is
involved has granted AI-processing consent, checks the output for faithfulness, and falls
back to a deterministic offline version otherwise. Nothing here raises on provider failure.

Faithfulness rule shared by every feature: the output may only name taxonomy skills that
appear in its input. An output that names any other skill is discarded (the offline version
is used) and the rejection is recorded in ``ai_runs``.
"""

import json
import uuid
from dataclasses import dataclass, field, replace
from typing import Any, Literal, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMResult, Prompt, get_llm, load_prompt, wrap_untrusted
from app.ai.schemas import (
    ApplicationBrief,
    InterviewQuestion,
    InterviewQuestionSet,
    MatchNarrative,
    ResumeChange,
    ResumeTailoring,
    TailoringSuggestion,
)
from app.ai.service import _try_llm, lexicon, record_run
from app.modules.matching.engine import Match

Audience = Literal["candidate", "recruiter"]
DraftKind = Literal["application_note", "cover_letter"]


@dataclass
class Generated:
    value: Any
    provider: str
    warnings: list[str] = field(default_factory=list)


async def candidate_ai_ok(db: AsyncSession, candidate_id: uuid.UUID) -> bool:
    """Has this candidate allowed their data to reach the model provider? Answered in
    Postgres (SECURITY DEFINER) so company contexts can ask without reading consents."""
    return bool(await db.scalar(select(func.cp_candidate_ai_ok(candidate_id))))


# ------------------------------------------------------------------ shared helpers


def match_facts(m: Match) -> dict[str, Any]:
    """The engine's own account of a match: the only facts explanations may use."""
    comps: dict[str, Any] = {}
    for k, c in m.components.items():
        comps[k] = {kk: vv for kk, vv in c.items() if kk not in ("weight",)}
    return {
        "score_percent": round(m.score * 100),
        "band": m.band,
        "highlights": m.highlights,
        "gaps": m.gaps,
        "components": comps,
    }


def _dump(obj: Any) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False, indent=1)


def _texts(value: Any) -> str:
    """All human-readable strings of a structured output, for faithfulness checks."""
    if isinstance(value, str):
        return value
    if hasattr(value, "model_dump"):
        value = value.model_dump()
    if isinstance(value, dict):
        return "\n".join(_texts(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(_texts(v) for v in value)
    return ""


async def _unsupported_skills(db: AsyncSession, output: str, source: str) -> list[str]:
    lex = await lexicon(db)
    allowed = {s.lower() for s in lex.find(source)}
    return [s for s in lex.find(output) if s.lower() not in allowed]


async def _generate(
    db: AsyncSession,
    *,
    task: str,
    prompt: Prompt,
    user_text: str,
    schema: type[Any] | None,
    allow_llm: bool,
    record: dict[str, Any],
    max_tokens: int = 900,
) -> tuple[Any, str] | None:
    """Provider attempt + faithfulness gate. None means: use the offline version."""
    llm = get_llm(task) if allow_llm else None
    if llm is None:
        return None
    call = (
        llm.structured(prompt, user_text, schema)
        if schema is not None
        else llm.text(prompt, user_text, max_tokens=max_tokens)
    )
    res: LLMResult | None = await _try_llm(db, llm, task, call, **record)
    if res is None:
        return None
    value = res.value.strip() if isinstance(res.value, str) else res.value
    if isinstance(value, str) and not value:
        return None
    bad = await _unsupported_skills(db, _texts(value), user_text)
    if bad:
        await record_run(
            db,
            task=task,
            provider=llm.provider,
            status="rejected",
            prompt_version=res.prompt_version,
            error=f"unsupported skills: {', '.join(bad[:5])}",
            **record,
        )
        return None
    return value, llm.provider


async def _offline_run(db: AsyncSession, task: str, record: dict[str, Any]) -> None:
    await record_run(
        db, task=task, provider="offline", status="ok", prompt_version="offline-v1", **record
    )


def _skills_of(m: Match) -> tuple[list[str], list[str], list[str]]:
    sk = m.components.get("skills", {})
    matched = cast(list[str], sk.get("matched", []))
    missing_req = cast(list[str], sk.get("missing_required", []))
    missing_pref = cast(list[str], sk.get("missing_preferred", []))
    return matched, missing_req, missing_pref


# ------------------------------------------------------------------ match explanations


async def explain_match(
    db: AsyncSession,
    *,
    m: Match,
    job_title: str,
    audience: Audience,
    allow_llm: bool,
    user_id: uuid.UUID,
    company_id: uuid.UUID | None,
    subject: tuple[str, Any],
) -> Generated:
    facts = {"job_title": job_title, **match_facts(m)}
    text = wrap_untrusted("match_data", _dump(facts))
    record = {"user_id": user_id, "company_id": company_id, "subject": subject, "text": text}
    who = (
        "the job seeker (address them as 'you')"
        if audience == "candidate"
        else ("a recruiter (refer to 'the candidate')")
    )
    base = load_prompt("match_explain")
    prompt = replace(base, system=base.system.replace("{audience}", who))
    got = await _generate(
        db,
        task="match_explain",
        prompt=prompt,
        user_text=text,
        schema=MatchNarrative,
        allow_llm=allow_llm,
        record=record,
    )
    if got is not None:
        return Generated(got[0], got[1])
    await _offline_run(db, "match_explain", record)
    return Generated(offline_explanation(m, job_title, audience), "offline")


def offline_explanation(m: Match, job_title: str, audience: Audience) -> MatchNarrative:
    subject = "You" if audience == "candidate" else "The candidate"
    pct = round(m.score * 100)
    if m.gated:
        return MatchNarrative(
            summary=f"This pairing is excluded from matching: {m.gated.replace('_', ' ')}.",
            concerns=[m.gated.replace("_", " ")],
        )
    parts = [f"{m.band.capitalize()} match for {job_title} ({pct}%)."]
    if m.highlights:
        parts.append(f"{subject}: {m.highlights[0].rstrip('.')}.")
    if m.gaps:
        parts.append(f"Main gap: {m.gaps[0]}.")
    return MatchNarrative(summary=" ".join(parts), strengths=m.highlights[:4], concerns=m.gaps[:4])


# ------------------------------------------------------------------ candidate writing


def candidate_material(snapshot: dict[str, Any]) -> dict[str, Any]:
    """What a writing prompt may see of a candidate: no contact details or links."""
    drop = {"email", "phone", "links", "captured_at", "salary_expectation"}
    out = {k: v for k, v in snapshot.items() if k not in drop}
    loc = out.get("location") or {}
    out["location"] = {"country": loc.get("country")}
    return out


def job_material(job: dict[str, Any]) -> dict[str, Any]:
    keep = (
        "title",
        "company_name",
        "description_md",
        "work_mode",
        "employment_type",
        "seniority",
        "min_years",
        "max_years",
        "location_country",
        "requirements",
    )
    return {k: job.get(k) for k in keep if job.get(k) not in (None, "", [])}


def _first_name(snapshot: dict[str, Any]) -> str:
    return (str(snapshot.get("full_name") or "").split() or ["Me"])[0]


async def _claim_warnings(
    db: AsyncSession, text: str, candidate: dict[str, Any], job: dict[str, Any]
) -> list[str]:
    """Skills the draft mentions that the job asks for but the candidate does not list:
    possibly fine ("eager to learn X"), possibly an over-claim. Flag for the user."""
    lex = await lexicon(db)
    have = {s.lower() for s in lex.find(_dump(candidate.get("skills", [])))}
    have |= {s.lower() for s in lex.find(_dump(candidate.get("experiences", [])))}
    out = []
    for s in lex.find(text):
        if s.lower() not in have:
            out.append(f"Mentions {s}, which isn't on your profile. Check the wording is accurate.")
    return out[:5]


async def draft_for_job(
    db: AsyncSession,
    *,
    kind: DraftKind,
    snapshot: dict[str, Any],
    job: dict[str, Any],
    m: Match,
    allow_llm: bool,
    user_id: uuid.UUID,
) -> Generated:
    cand, jm = candidate_material(snapshot), job_material(job)
    cand["first_name"] = _first_name(snapshot)
    cand.pop("full_name", None)
    text = (
        wrap_untrusted("candidate_profile", _dump(cand))
        + "\n\n"
        + wrap_untrusted("job", _dump(jm))
        + "\n\n"
        + wrap_untrusted("match_data", _dump(match_facts(m)))
    )
    record = {"user_id": user_id, "subject": ("job", job.get("id")), "text": text}
    got = await _generate(
        db,
        task=kind,
        prompt=load_prompt(kind),
        user_text=text,
        schema=None,
        allow_llm=allow_llm,
        record=record,
        max_tokens=700 if kind == "cover_letter" else 350,
    )
    if got is not None:
        return Generated(got[0], got[1], await _claim_warnings(db, got[0], cand, jm))
    await _offline_run(db, kind, record)
    return Generated(offline_draft(kind, snapshot, job, m), "offline")


def offline_draft(kind: DraftKind, snapshot: dict[str, Any], job: dict[str, Any], m: Match) -> str:
    matched, _, _ = _skills_of(m)
    title, company = job.get("title", "this role"), job.get("company_name", "your team")
    years = float(snapshot.get("total_years") or 0)
    exps = snapshot.get("experiences") or []
    recent = exps[0]["title"] if exps else None
    bg = f"{years:g} years of experience" if years else "my experience"
    if recent:
        bg += f", most recently as {recent}"
    skills = ", ".join(matched[:3])
    skill_line = (
        f" I've worked hands-on with {skills}, which this role relies on." if skills else ""
    )
    if kind == "application_note":
        return (
            f"I'm excited to apply for the {title} role at {company}. I bring {bg}.{skill_line} "
            "I'd welcome the chance to talk about how I can contribute to the team."
        )
    name = _first_name(snapshot)
    return (
        "Dear hiring team,\n\n"
        f"I'm applying for the {title} position at {company}. The role lines up closely with "
        f"the work I want to keep doing, and I believe my background is a good fit.\n\n"
        f"I bring {bg}.{skill_line}\n\n"
        "I'd value the opportunity to discuss how my experience could help your team. "
        "Thank you for your time and consideration.\n\n"
        f"Best regards,\n{name}"
    )


async def tailor_resume(
    db: AsyncSession,
    *,
    snapshot: dict[str, Any],
    job: dict[str, Any],
    m: Match,
    allow_llm: bool,
    user_id: uuid.UUID,
) -> Generated:
    cand, jm = candidate_material(snapshot), job_material(job)
    cand.pop("full_name", None)
    text = (
        wrap_untrusted("candidate_profile", _dump(cand))
        + "\n\n"
        + wrap_untrusted("job", _dump(jm))
        + "\n\n"
        + wrap_untrusted("match_data", _dump(match_facts(m)))
    )
    record = {"user_id": user_id, "subject": ("job", job.get("id")), "text": text}
    got = await _generate(
        db,
        task="resume_tailor",
        prompt=load_prompt("resume_tailor"),
        user_text=text,
        schema=ResumeTailoring,
        allow_llm=allow_llm,
        record=record,
    )
    matched, missing_req, missing_pref = _skills_of(m)
    if got is not None:
        t = cast(ResumeTailoring, got[0])
        # Only skills the candidate really lists may be "emphasised"; the rest are gaps.
        have = {s.lower() for s in (x["name"] for x in snapshot.get("skills", []))}
        emphasize = [s for s in t.emphasize_skills if s.lower() in have]
        moved = [s for s in t.emphasize_skills if s.lower() not in have]
        gaps = list(dict.fromkeys([*t.gaps_to_address, *moved]))
        changes = tailor_changes(snapshot, job, matched)
        return Generated(
            t.model_copy(
                update={"emphasize_skills": emphasize, "gaps_to_address": gaps, "changes": changes}
            ),
            got[1],
        )
    await _offline_run(db, "resume_tailor", record)
    t = offline_tailoring(snapshot, job, matched, missing_req, missing_pref)
    return Generated(
        t.model_copy(update={"changes": tailor_changes(snapshot, job, matched)}), "offline"
    )


def tailor_changes(
    snapshot: dict[str, Any], job: dict[str, Any], matched: list[str]
) -> list[ResumeChange]:
    """Concrete before -> after edits for one job. They only reorder or surface what the
    profile already contains (skills the person lists that this job asks for), so nothing
    is invented. Nothing is applied until the person accepts it."""
    have = {x["name"].lower(): x["name"] for x in snapshot.get("skills", [])}
    lead = [have[s.lower()] for s in matched if s.lower() in have][:3]
    if not lead:
        return []
    title = str(job.get("title") or "this role")
    out: list[ResumeChange] = []
    headline = str(snapshot.get("headline") or "").strip()
    missing_in_headline = [s for s in lead if s.lower() not in headline.lower()]
    if missing_in_headline:
        after = (
            f"{headline} | {', '.join(missing_in_headline[:2])}" if headline else ", ".join(lead)
        )
        out.append(
            ResumeChange(
                id="headline",
                field="headline",
                label="Headline",
                before=headline,
                after=after[:200],
                why=f"Recruiters read the headline first; it now names skills {title} asks for.",
            )
        )
    summary = str(snapshot.get("summary") or "").strip()
    missing_in_summary = [s for s in lead if s.lower() not in summary.lower()]
    if missing_in_summary:
        line = f"Hands-on with {', '.join(missing_in_summary)}."
        after = f"{summary} {line}".strip() if summary else line
        out.append(
            ResumeChange(
                id="summary",
                field="summary",
                label="Summary",
                before=summary,
                after=after[:5000],
                why="Puts the overlap with this role up front, using skills already listed.",
            )
        )
    return out


def offline_tailoring(
    snapshot: dict[str, Any],
    job: dict[str, Any],
    matched: list[str],
    missing_req: list[str],
    missing_pref: list[str],
) -> ResumeTailoring:
    title = job.get("title", "the role")
    tips: list[TailoringSuggestion] = []
    headline = str(snapshot.get("headline") or "")
    if title.split()[-1].lower() not in headline.lower():
        tips.append(
            TailoringSuggestion(
                section="headline",
                suggestion=f"Make your headline reflect the {title} role you're targeting.",
                reason="Recruiters scan the headline first.",
            )
        )
    if matched:
        tips.append(
            TailoringSuggestion(
                section="skills",
                suggestion="List " + ", ".join(matched[:5]) + " at the top of your skills.",
                reason="These are the job's requirements you already meet.",
            )
        )
        exps = snapshot.get("experiences") or []
        recent = exps[0] if exps else None
        if recent:
            desc = str(recent.get("description") or "").lower()
            unseen = [s for s in matched if s.lower() not in desc][:3]
            if unseen:
                tips.append(
                    TailoringSuggestion(
                        section="experience",
                        suggestion=(
                            f"In your {recent['title']} role, describe where you used "
                            + ", ".join(unseen)
                            + "."
                        ),
                        reason="Skills backed by real work carry more weight than a list.",
                    )
                )
    if not snapshot.get("summary"):
        tips.append(
            TailoringSuggestion(
                section="summary",
                suggestion="Add a two-sentence summary of your experience relevant to this job.",
                reason="It gives context before the details.",
            )
        )
    return ResumeTailoring(
        suggestions=tips,
        emphasize_skills=matched[:10],
        gaps_to_address=[*missing_req, *missing_pref][:8],
    )


# ------------------------------------------------------------------ recruiter writing


def application_material(detail_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Recruiter-side prompts never include contact details, links or the candidate's name."""
    out = candidate_material(detail_snapshot)
    out.pop("full_name", None)
    return out


async def application_brief(
    db: AsyncSession,
    *,
    snapshot: dict[str, Any],
    job: dict[str, Any],
    m: Match | None,
    note: str | None,
    allow_llm: bool,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    application_id: uuid.UUID,
) -> Generated:
    cand, jm = application_material(snapshot), job_material(job)
    text = (
        wrap_untrusted("job", _dump(jm))
        + "\n\n"
        + wrap_untrusted("candidate_snapshot", _dump(cand))
        + ("\n\n" + wrap_untrusted("match_data", _dump(match_facts(m))) if m else "")
        + ("\n\n" + wrap_untrusted("candidate_note", note) if note else "")
    )
    record = {
        "user_id": user_id,
        "company_id": company_id,
        "subject": ("application", application_id),
        "text": text,
    }
    got = await _generate(
        db,
        task="application_brief",
        prompt=load_prompt("application_brief"),
        user_text=text,
        schema=ApplicationBrief,
        allow_llm=allow_llm,
        record=record,
    )
    if got is not None:
        return Generated(got[0], got[1])
    await _offline_run(db, "application_brief", record)
    return Generated(offline_brief(snapshot, job, m), "offline")


def offline_brief(
    snapshot: dict[str, Any], job: dict[str, Any], m: Match | None
) -> ApplicationBrief:
    years = float(snapshot.get("total_years") or 0)
    exps = snapshot.get("experiences") or []
    roles = ", ".join(e["title"] for e in exps[:2])
    parts = [f"{years:g} years of experience" + (f" ({roles})." if roles else ".")]
    if m is not None:
        parts.append(
            f"{m.band.capitalize()} match for {job.get('title')} ({round(m.score * 100)}%)."
        )
    return ApplicationBrief(
        summary=" ".join(parts),
        strengths=(m.highlights[:5] if m else []),
        concerns=(m.gaps[:5] if m else []),
    )


async def interview_questions(
    db: AsyncSession,
    *,
    snapshot: dict[str, Any],
    job: dict[str, Any],
    m: Match | None,
    allow_llm: bool,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    application_id: uuid.UUID,
) -> Generated:
    cand = application_material(snapshot)
    cand = {k: cand.get(k) for k in ("seniority", "total_years", "experiences", "skills")}
    jm = job_material(job)
    text = (
        wrap_untrusted("job", _dump(jm))
        + "\n\n"
        + wrap_untrusted("candidate", _dump(cand))
        + ("\n\n" + wrap_untrusted("match_data", _dump(match_facts(m))) if m else "")
    )
    record = {
        "user_id": user_id,
        "company_id": company_id,
        "subject": ("application", application_id),
        "text": text,
    }
    got = await _generate(
        db,
        task="interview_questions",
        prompt=load_prompt("interview_questions"),
        user_text=text,
        schema=InterviewQuestionSet,
        allow_llm=allow_llm,
        record=record,
    )
    if got is not None:
        return Generated(got[0], got[1])
    await _offline_run(db, "interview_questions", record)
    return Generated(offline_questions(snapshot, job, m), "offline")


def offline_questions(
    snapshot: dict[str, Any], job: dict[str, Any], m: Match | None
) -> InterviewQuestionSet:
    qs: list[InterviewQuestion] = []
    matched, missing_req, missing_pref = _skills_of(m) if m else ([], [], [])
    req_names = [
        r["name"] for r in job.get("requirements", []) if r.get("importance") == "required"
    ]
    verify = [s for s in req_names if s in matched][:3] or matched[:3]
    for s in verify:
        qs.append(
            InterviewQuestion(
                question=f"Walk me through a recent piece of work where you used {s}. "
                "What did you decide, and what would you do differently?",
                purpose=f"Verifies depth of hands-on {s} experience.",
                skill=s,
                kind="technical",
            )
        )
    for s in [*missing_req, *missing_pref][:2]:
        qs.append(
            InterviewQuestion(
                question=f"This role uses {s}. What's your exposure to it, and how would you "
                "get up to speed?",
                purpose=f"Probes a gap: {s} isn't on the candidate's profile.",
                skill=s,
                kind="technical",
            )
        )
    exps = snapshot.get("experiences") or []
    if exps:
        qs.append(
            InterviewQuestion(
                question=f"What was the most significant outcome you owned as {exps[0]['title']}?",
                purpose="Shows scope and impact in the most relevant recent role.",
                kind="experience",
            )
        )
    qs.append(
        InterviewQuestion(
            question="Tell me about a time you disagreed with a technical decision. "
            "How did you handle it?",
            purpose="Collaboration and judgement under disagreement.",
            kind="behavioral",
        )
    )
    qs.append(
        InterviewQuestion(
            question=f"What draws you to the {job.get('title', 'role')} role?",
            purpose="Motivation and fit with the role's focus.",
            kind="motivation",
        )
    )
    return InterviewQuestionSet(questions=qs[:8])


async def outreach_draft(
    db: AsyncSession,
    *,
    card: dict[str, Any],
    job: dict[str, Any],
    m: Match | None,
    allow_llm: bool,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    candidate_id: uuid.UUID,
) -> Generated:
    anon = {
        k: card.get(k) for k in ("title", "seniority", "total_years", "top_skills", "recent_roles")
    }
    jm = job_material(job)
    jm.pop("description_md", None)
    text = (
        wrap_untrusted("job", _dump(jm))
        + "\n\n"
        + wrap_untrusted("candidate_summary", _dump(anon))
        + ("\n\n" + wrap_untrusted("match_data", _dump({"highlights": m.highlights})) if m else "")
    )
    record = {
        "user_id": user_id,
        "company_id": company_id,
        "subject": ("candidate", candidate_id),
        "text": text,
    }
    got = await _generate(
        db,
        task="outreach_draft",
        prompt=load_prompt("outreach_draft"),
        user_text=text,
        schema=None,
        allow_llm=allow_llm,
        record=record,
        max_tokens=300,
    )
    if got is not None:
        return Generated(got[0], got[1])
    await _offline_run(db, "outreach_draft", record)
    return Generated(offline_outreach(card, job, m), "offline")


def offline_outreach(card: dict[str, Any], job: dict[str, Any], m: Match | None) -> str:
    title, company = job.get("title", "a role"), job.get("company_name", "our team")
    matched, _, _ = _skills_of(m) if m else ([], [], [])
    skills = ", ".join(matched[:3]) or ", ".join((card.get("top_skills") or [])[:3])
    why = f" Your background in {skills} stood out" if skills else " Your background stood out"
    return (
        f"Hi, I'm hiring for a {title} at {company}.{why}, and I think it could be a strong "
        "fit. If you're open to it, accept this request and we can set up a short call to "
        "talk it through."
    )
