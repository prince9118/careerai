"""Optional LLM re-ranking of the engine's shortlist (top RERANK_N).

The engine stays the source of truth: the final score blends the engine score with the
model's 0-100 judgement (``BLEND``), the model sees only structured features (never names,
contact details or free text), and only ids from the shortlist are accepted. Candidates
without AI-processing consent are never sent; they keep their engine score.
"""

import json
import uuid
from dataclasses import replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient, get_llm, load_prompt, wrap_untrusted
from app.ai.schemas import RerankResult
from app.ai.service import _try_llm
from app.modules.matching.engine import (
    RANKING_VERSION,
    CandidateFeatures,
    Direction,
    JobFeatures,
    Match,
    band,
)

RERANK_N = 20
BLEND = 0.4  # weight of the model's judgement in the final score
RERANK_VERSION = "rerank-v1"


def candidate_facts(c: CandidateFeatures, *, include_salary: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "seniority": c.seniority.value if c.seniority else None,
        "total_years": round(c.total_years, 1),
        "skills": sorted((f"{s.name} ({y:g}y)" if y else s.name) for s, y in c.skills.values()),
        "recent_titles": c.recent_titles[:3],
        "desired_titles": c.desired_titles[:3],
        "country": c.country,
        "work_modes": c.work_modes,
        "willing_to_relocate": c.willing_to_relocate,
    }
    if include_salary and c.min_salary:
        out["min_salary"] = f"{c.min_salary} {c.salary_currency}/{c.salary_period}"
    return out


def job_facts(j: JobFeatures) -> dict[str, Any]:
    return {
        "title": j.title,
        "seniority": j.seniority.value if j.seniority else None,
        "years": [j.min_years, j.max_years],
        "required": [r.skill.name for r in j.requirements if r.importance == "required"],
        "preferred": [r.skill.name for r in j.requirements if r.importance == "preferred"],
        "work_mode": j.work_mode,
        "country": j.country,
        "employment_type": j.employment_type,
        "salary": [j.salary_min, j.salary_max, j.salary_currency] if j.salary_min else None,
        "industry": j.company_industry,
    }


def blend(m: Match, llm_score: int, reason: str) -> Match:
    final = round((1 - BLEND) * m.score + BLEND * (llm_score / 100), 4)
    return replace(
        m,
        score=final,
        band=band(final),
        ranking_version=f"{RANKING_VERSION}+{RERANK_VERSION}",
        rerank={"score": llm_score / 100, "reason": reason, "engine_score": m.score},
    )


def build_input[K](
    direction: Direction, anchor: dict[str, Any], sendable: list[tuple[K, Match, dict[str, Any]]]
) -> tuple[dict[str, K], str]:
    """Opaque option ids (o0, o1, ...) and the delimited prompt input."""
    keys = {f"o{n}": i for n, (i, _, _) in enumerate(sendable)}
    payload = [
        {"id": k, "engine_score": round(m.score * 100), **f}
        for k, (_, m, f) in zip(keys, sendable, strict=True)
    ]
    kind = "candidate" if direction == "candidate_to_job" else "job"
    text = (
        wrap_untrusted(f"anchor_{kind}", json.dumps(anchor, default=str))
        + "\n\n"
        + wrap_untrusted("options", json.dumps(payload, default=str))
    )
    return keys, text


def apply[K](
    head: list[tuple[K, Match]], keys: dict[str, K], result: RerankResult
) -> list[tuple[K, Match]] | None:
    """Blend model judgements into the shortlist; ids outside ``keys`` are ignored."""
    judged: dict[K, tuple[int, str]] = {}
    for item in result.items:
        if item.id in keys and keys[item.id] not in judged:
            judged[keys[item.id]] = (item.score, item.reason)
    if not judged:
        return None
    out = [(i, blend(m, *judged[i]) if i in judged else m) for i, m in head]
    out.sort(key=lambda x: -x[1].score)
    return out


async def rerank(
    db: AsyncSession,
    *,
    direction: Direction,
    anchor: dict[str, Any],
    options: list[tuple[uuid.UUID, Match, dict[str, Any], bool]],
    user_id: uuid.UUID,
    company_id: uuid.UUID | None,
    subject: tuple[str, Any],
    llm: LLMClient | None = None,
) -> tuple[list[tuple[uuid.UUID, Match]], bool]:
    """``options``: (id, engine match, facts, may_send) in engine order.
    Returns the re-sorted list and whether a model judgement was applied."""
    llm = llm or get_llm("rerank")
    unchanged = [(i, m) for i, m, _, _ in options]
    head, tail = options[:RERANK_N], options[RERANK_N:]
    sendable = [(i, m, f) for i, m, f, ok in head if ok]
    if llm is None or len(sendable) < 2:
        return unchanged, False
    keys, text = build_input(direction, anchor, sendable)
    res = await _try_llm(
        db,
        llm,
        "rerank",
        llm.structured(load_prompt("rerank"), text, RerankResult),
        user_id=user_id,
        company_id=company_id,
        subject=subject,
        text=text,
        meta={"direction": direction, "n": len(sendable)},
    )
    if res is None:
        return unchanged, False
    out = apply([(i, m) for i, m, _, _ in head], keys, res.value)
    if out is None:
        return unchanged, False
    return out + [(i, m) for i, m, _, _ in tail], True
