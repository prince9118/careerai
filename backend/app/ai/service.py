"""AI task orchestration: provider when available and permitted, offline otherwise.

Every function records an ``ai_runs`` row and never raises on provider failure: it falls
back to the deterministic offline implementation so the product keeps working.
"""

import logging
import time
import uuid
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import offline
from app.ai.llm import (
    LLMClient,
    LLMError,
    LLMResult,
    Usage,
    get_llm,
    input_hash,
    load_prompt,
    wrap_untrusted,
)
from app.ai.models import AIRun
from app.ai.schemas import JobRequirementsProposal, ParsedResume, PreferencePatch
from app.modules.skills.models import Skill

log = logging.getLogger(__name__)

_LEXICON: tuple[float, offline.Lexicon] | None = None
LEXICON_TTL = 300.0


async def lexicon(db: AsyncSession) -> offline.Lexicon:
    """Verified taxonomy as a matcher, cached for five minutes."""
    global _LEXICON
    now = time.monotonic()
    if _LEXICON is None or now - _LEXICON[0] > LEXICON_TTL:
        rows = (
            await db.execute(select(Skill.name, Skill.aliases).where(Skill.is_verified.is_(True)))
        ).all()
        _LEXICON = (now, offline.Lexicon.build((n, list(a or [])) for n, a in rows))
    return _LEXICON[1]


async def record_run(
    db: AsyncSession,
    *,
    task: str,
    provider: str,
    status: str,
    usage: Usage | None = None,
    prompt_version: str | None = None,
    subject: tuple[str, Any] | None = None,
    user_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    text: str | None = None,
    error: str | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    usage = usage or Usage()
    await db.execute(
        insert(AIRun.__table__).values(  # type: ignore[arg-type]
            id=uuid.uuid4(),
            task=task,
            provider=provider,
            model=usage.model,
            prompt_version=prompt_version,
            subject_type=subject[0] if subject else None,
            subject_id=str(subject[1]) if subject else None,
            user_id=user_id,
            company_id=company_id,
            input_hash=input_hash(text) if text else None,
            status=status,
            latency_ms=usage.latency_ms,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=usage.cost_usd,
            error=(error or "")[:500] or None,
            metadata=meta or {},
        )
    )


async def _canonical_skill_names(db: AsyncSession, names: list[str]) -> dict[str, str]:
    """Map lower-cased names to taxonomy spellings without creating new skills."""
    from app.modules.skills import service as skills

    resolved = await skills.resolve(db, names, create=False)
    return {skills.key(raw): s.name for raw, s in resolved.items()}


async def _try_llm(
    db: AsyncSession, llm: LLMClient, task: str, call: Any, **record: Any
) -> LLMResult | None:
    extra = record.pop("meta", None) or {}
    try:
        result: LLMResult = await call
    except LLMError as e:
        log.warning("llm %s failed, using offline fallback: %s", task, e)
        await record_run(
            db,
            task=task,
            provider=llm.provider,
            status="error",
            error=str(e),
            meta=extra,
            **record,
        )
        return None
    await record_run(
        db,
        task=task,
        provider=llm.provider,
        status="ok",
        usage=result.usage,
        prompt_version=result.prompt_version,
        meta={"attempts": result.attempts, **extra},
        **record,
    )
    return result


# ------------------------------------------------------------------ resume


async def parse_resume_text(
    db: AsyncSession, text: str, *, allow_llm: bool, user_id: uuid.UUID, resume_id: uuid.UUID
) -> tuple[ParsedResume, str]:
    record: dict[str, Any] = {"subject": ("resume", resume_id), "user_id": user_id, "text": text}
    llm = get_llm("resume_parse") if allow_llm else None
    parsed: ParsedResume | None = None
    provider = "offline"
    if llm is not None:
        prompt = load_prompt("resume_parse")
        res = await _try_llm(
            db,
            llm,
            "resume_parse",
            llm.structured(prompt, wrap_untrusted("resume", text), ParsedResume),
            **record,
        )
        if res is not None:
            parsed, provider = res.value, llm.provider
    if parsed is None:
        start = time.perf_counter()
        parsed = offline.parse_resume(text, await lexicon(db))
        await record_run(
            db,
            task="resume_parse",
            provider="offline",
            status="ok",
            usage=Usage(latency_ms=int((time.perf_counter() - start) * 1000)),
            prompt_version="offline-v1",
            **record,
        )
    # Canonicalise skill spellings and drop duplicates.
    canon = await _canonical_skill_names(db, [s.name for s in parsed.skills])
    seen: set[str] = set()
    skills = []
    for s in parsed.skills:
        name = canon.get(s.name.strip().lower(), s.name.strip())
        if name.lower() not in seen:
            seen.add(name.lower())
            skills.append(s.model_copy(update={"name": name}))
    parsed.skills = skills
    return parsed, provider


# ------------------------------------------------------------------ job descriptions


async def extract_requirements(
    db: AsyncSession,
    *,
    title: str,
    description: str,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    job_id: uuid.UUID,
) -> tuple[JobRequirementsProposal, str]:
    text = f"Title: {title}\n\n{description}"
    record: dict[str, Any] = {
        "subject": ("job", job_id),
        "user_id": user_id,
        "company_id": company_id,
        "text": text,
    }
    llm = get_llm("jd_extract")
    proposal: JobRequirementsProposal | None = None
    provider = "offline"
    if llm is not None:
        res = await _try_llm(
            db,
            llm,
            "jd_extract",
            llm.structured(
                load_prompt("jd_extract"),
                wrap_untrusted("job_description", text),
                JobRequirementsProposal,
            ),
            **record,
        )
        if res is not None:
            proposal, provider = res.value, llm.provider
    if proposal is None:
        proposal = offline.extract_requirements(text, await lexicon(db))
        await record_run(
            db,
            task="jd_extract",
            provider="offline",
            status="ok",
            prompt_version="offline-v1",
            **record,
        )
    canon = await _canonical_skill_names(db, [s.name for s in proposal.skills])
    merged: dict[str, Any] = {}
    for s in proposal.skills:
        name = canon.get(s.name.strip().lower(), s.name.strip())
        if name.lower() not in merged:
            merged[name.lower()] = s.model_copy(update={"name": name})
    proposal.skills = list(merged.values())
    return proposal, provider


async def generate_description(
    db: AsyncSession,
    *,
    title: str,
    company: str,
    brief: str,
    skills: list[str],
    work_mode: str | None,
    seniority: str | None,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
) -> tuple[str, str]:
    facts = (
        f"Company: {company}\nTitle: {title}\nSeniority: {seniority or 'unspecified'}\n"
        f"Work mode: {work_mode or 'unspecified'}\n"
        f"Key skills: {', '.join(skills) or 'unspecified'}\n\n"
        + wrap_untrusted("recruiter_brief", brief)
    )
    record: dict[str, Any] = {"user_id": user_id, "company_id": company_id, "text": facts}
    llm = get_llm("jd_generate")
    if llm is not None:
        res = await _try_llm(
            db, llm, "jd_generate", llm.text(load_prompt("jd_generate"), facts), **record
        )
        if res is not None and str(res.value).strip():
            return str(res.value).strip(), llm.provider
    md = offline.generate_description(title, company, brief, skills, work_mode, seniority)
    await record_run(
        db,
        task="jd_generate",
        provider="offline",
        status="ok",
        prompt_version="offline-v1",
        **record,
    )
    return md, "offline"


# ------------------------------------------------------------------ preferences


async def extract_preferences(
    db: AsyncSession, text: str, *, allow_llm: bool, user_id: uuid.UUID
) -> tuple[PreferencePatch, str]:
    record: dict[str, Any] = {"user_id": user_id, "text": text}
    llm = get_llm("preference_extract") if allow_llm else None
    if llm is not None:
        res = await _try_llm(
            db,
            llm,
            "preference_extract",
            llm.structured(
                load_prompt("preference_extract"),
                wrap_untrusted("preferences", text),
                PreferencePatch,
            ),
            **record,
        )
        if res is not None:
            return res.value, llm.provider
    patch = offline.extract_preferences(text)
    await record_run(
        db,
        task="preference_extract",
        provider="offline",
        status="ok",
        prompt_version="offline-v1",
        **record,
    )
    return patch, "offline"
