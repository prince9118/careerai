"""Agent runtime: one loop for both agents.

Each user turn yields UI events (SSE): tool.started / tool.completed / action.proposed /
message.delta / message.completed / error. Rules enforced here, not trusted to the model:

1. Tool arguments are validated with the tool's Pydantic model.
2. The tool's permission is checked against the caller's context; tools run as the user.
3. Write tools never execute from the model's turn: they create a PendingAction (10 min).
4. At most MAX_STEPS tool iterations per turn.
"""

import json
import re
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient, LLMError, get_llm, load_prompt
from app.ai.service import record_run
from app.core.context import RequestContext
from app.core.errors import AppError
from app.core.ids import uuid7
from app.modules.assistant import tools as T
from app.modules.assistant.models import AgentMemory, Conversation, Message, PendingAction

MAX_STEPS = 6
HISTORY = 16
ACTION_TTL = timedelta(minutes=10)
MAX_TOOL_JSON = 6000

Event = dict[str, Any]


def _ev(kind: str, **data: Any) -> Event:
    return {"event": kind, "data": data}


def agent_type(ctx: RequestContext) -> str:
    return "career" if ctx.candidate_id else "recruiter"


async def _memories(db: AsyncSession, ctx: RequestContext) -> list[str]:
    rows = (
        await db.scalars(
            select(AgentMemory.content)
            .where(AgentMemory.user_id == ctx.user_id)
            .order_by(AgentMemory.created_at.desc())
            .limit(20)
        )
    ).all()
    return list(rows)


async def run_tool(
    db: AsyncSession, ctx: RequestContext, conv: Conversation, name: str, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], list[Event], list[dict[str, Any]]]:
    """Validate, authorise and run (or propose) one tool call. Returns (model payload, events, cards)."""
    tool = T.REGISTRY.get(name)
    if tool is None or tool.agent != conv.agent_type:
        return {"error": "unknown_tool"}, [], []
    try:
        args = tool.args.model_validate(raw_args)
    except ValidationError as e:
        return {"error": "invalid_arguments", "details": e.errors()[:5]}, [], []
    if tool.permission is not None and not ctx.has(tool.permission):
        return (
            {"error": "forbidden"},
            [_ev("tool.completed", tool=name, summary="Not permitted")],
            [],
        )

    events = [_ev("tool.started", tool=name)]
    # Tools call the same services as the REST API, and those commit their own work, so no
    # savepoint here: a failed tool rolls back, and the user's message was committed earlier.
    try:
        if tool.write:
            assert tool.preview is not None
            preview = await tool.preview(db, ctx, args)
            action = PendingAction(
                id=uuid7(),
                conversation_id=conv.id,
                user_id=ctx.user_id,
                company_id=ctx.company_id,
                tool_name=name,
                arguments=args.model_dump(mode="json"),
                preview=preview,
                expires_at=datetime.now(UTC) + ACTION_TTL,
            )
            db.add(action)
            await db.commit()
            card = {
                "type": "action",
                "id": str(action.id),
                "tool": name,
                "status": "pending",
                **preview,
            }
            events.append(
                _ev(
                    "action.proposed",
                    action_id=str(action.id),
                    tool=name,
                    preview=preview,
                    expires_at=action.expires_at.isoformat(),
                )
            )
            return {"status": "awaiting_user_confirmation", "preview": preview}, events, [card]
        result = await tool.run(db, ctx, args)
        await db.commit()
    except AppError as e:
        await db.rollback()
        events.append(_ev("tool.completed", tool=name, summary=e.detail))
        return {"error": e.code, "detail": e.detail}, events, []
    events.append(_ev("tool.completed", tool=name, summary=result.summary, cards=result.cards))
    return {"result": result.data}, events, result.cards


async def handle_message(
    db: AsyncSession, ctx: RequestContext, conv: Conversation, text: str
) -> AsyncIterator[Event]:
    db.add(
        Message(id=uuid7(), conversation_id=conv.id, user_id=ctx.user_id, role="user", content=text)
    )
    if conv.title == "New conversation":
        conv.title = text.strip()[:80] or conv.title
    await db.commit()

    llm = get_llm("assistant")
    cards: list[dict[str, Any]] = []
    if llm is not None:
        reply: str | None = None
        try:
            async for ev in _llm_turn(db, ctx, conv, llm, cards):
                if ev["event"] == "_final":
                    reply = ev["data"]["text"]
                else:
                    yield ev
        except LLMError as e:
            await record_run(
                db,
                task="agent_turn",
                provider=llm.provider,
                status="error",
                error=str(e),
                user_id=ctx.user_id,
                company_id=ctx.company_id,
            )
            reply = None
        if reply is None:
            reply = "I couldn't reach the AI service just now. Here's what I can do offline:\n\n"
            async for ev in _offline_turn(db, ctx, conv, text, cards):
                if ev["event"] == "_final":
                    reply += ev["data"]["text"]
                else:
                    yield ev
    else:
        reply = ""
        async for ev in _offline_turn(db, ctx, conv, text, cards):
            if ev["event"] == "_final":
                reply = ev["data"]["text"]
            else:
                yield ev

    for chunk in re.findall(r"\S+\s*", reply):
        yield _ev("message.delta", text=chunk)
    msg = Message(
        id=uuid7(),
        conversation_id=conv.id,
        user_id=ctx.user_id,
        role="assistant",
        content=reply,
        cards=cards or None,
    )
    db.add(msg)
    conv.updated_at = datetime.now(UTC)
    await db.commit()
    yield _ev("message.completed", message_id=str(msg.id), cards=cards)


# ------------------------------------------------------------------ LLM loop


async def _llm_turn(
    db: AsyncSession,
    ctx: RequestContext,
    conv: Conversation,
    llm: LLMClient,
    cards: list[dict[str, Any]],
) -> AsyncIterator[Event]:
    prompt = load_prompt(f"{conv.agent_type}_agent")
    memories = await _memories(db, ctx)
    system = prompt.system + (
        "\n\nThings the user asked you to remember:\n- " + "\n- ".join(memories) if memories else ""
    )
    history = (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id, Message.role.in_(["user", "assistant"]))
            .order_by(Message.created_at.desc())
            .limit(HISTORY)
        )
    ).all()
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    messages += [{"role": m.role, "content": m.content} for m in reversed(history)]
    schemas = [t.schema() for t in T.tools_for(conv.agent_type)]
    usage_in = usage_out = 0
    for _ in range(MAX_STEPS):
        reply = await llm.chat(messages, schemas)
        usage_in += reply.usage.input_tokens
        usage_out += reply.usage.output_tokens
        if not reply.tool_calls:
            await record_run(
                db,
                task="agent_turn",
                provider=llm.provider,
                status="ok",
                usage=reply.usage,
                prompt_version=prompt.version,
                user_id=ctx.user_id,
                company_id=ctx.company_id,
                meta={"input_tokens_total": usage_in, "output_tokens_total": usage_out},
            )
            yield _ev("_final", text=reply.content or "")
            return
        messages.append(
            {
                "role": "assistant",
                "content": reply.content or "",
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.name, "arguments": c.arguments},
                    }
                    for c in reply.tool_calls
                ],
            }
        )
        for call in reply.tool_calls:
            try:
                raw = json.loads(call.arguments or "{}")
                if not isinstance(raw, dict):
                    raise ValueError
            except ValueError:
                payload: dict[str, Any] = {"error": "arguments_not_json"}
                events: list[Event] = []
                new_cards: list[dict[str, Any]] = []
            else:
                payload, events, new_cards = await run_tool(db, ctx, conv, call.name, raw)
            for ev in events:
                yield ev
            cards.extend(new_cards)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(payload, default=str)[:MAX_TOOL_JSON],
                }
            )
    yield _ev(
        "_final",
        text="I've gathered what I can for now. Is there anything specific you'd like next?",
    )


# ------------------------------------------------------------------ offline intent router


_STAGE_WORDS = {
    "screen": "screening",
    "screening": "screening",
    "shortlist": "shortlisted",
    "shortlisted": "shortlisted",
    "interview": "interviewing",
    "interviewing": "interviewing",
    "offer": "offer",
    "hire": "hired",
    "hired": "hired",
    "reject": "rejected",
    "rejected": "rejected",
}


def _lines(items: list[dict[str, Any]], fmt: Any) -> str:
    return "\n".join(f"- {fmt(i)}" for i in items) if items else "Nothing found yet."


def _pct(x: Any) -> str:
    return f"{round(float(x) * 100)}%" if x is not None else "n/a"


async def _offline_turn(
    db: AsyncSession,
    ctx: RequestContext,
    conv: Conversation,
    text: str,
    cards: list[dict[str, Any]],
) -> AsyncIterator[Event]:
    t = text.lower().strip()

    async def call(name: str, args: dict[str, Any]) -> dict[str, Any]:
        payload, events, new_cards = await run_tool(db, ctx, conv, name, args)
        for ev in events:
            yield_buffer.append(ev)
        cards.extend(new_cards)
        return payload

    yield_buffer: list[Event] = []
    reply: str
    if conv.agent_type == "career":
        reply = await _career_offline(t, text, call)
    else:
        reply = await _recruiter_offline(t, text, call)
    for ev in yield_buffer:
        yield ev
    yield _ev("_final", text=reply)


async def _career_offline(t: str, text: str, call: Any) -> str:
    if re.search(r"\b(apply|save)\b", t):
        verb = "apply" if "apply" in t else "save"
        recs = (await call("get_recommendations", {"limit": 10})).get("result", [])
        words = {
            w
            for w in re.findall(r"[a-z]{3,}", t)
            if w
            not in {"apply", "save", "the", "job", "for", "role", "please", "this", "that", "and"}
        }
        best = max(
            recs,
            key=lambda r: len(
                words & set(re.findall(r"[a-z]{3,}", (r["title"] + " " + r["company"]).lower()))
            ),
            default=None,
        )
        if best is None or not words & set(
            re.findall(r"[a-z]{3,}", (best["title"] + " " + best["company"]).lower())
        ):
            return 'Which job? Name it (e.g. "apply to the Backend Engineer role at Acme") or pick one from your recommendations.'
        tool = "apply_to_job" if verb == "apply" else "save_job"
        res = await call(tool, {"job_id": best["id"]})
        if "error" in res:
            return f"I couldn't prepare that: {res.get('detail', res['error'])}."
        return f"I've prepared this for you: **{res['preview']['title']}**. Confirm it below to go ahead."
    if re.search(r"\b(skill|gap|learn|improve|missing)\b", t):
        gaps = (await call("skill_gap", {})).get("result", [])
        return "Skills that would improve the most matches:\n" + _lines(
            gaps,
            lambda g: (
                f"**{g['skill']}** ({g['importance']}), improves {g['jobs_improved']} match(es)"
            ),
        )
    if re.search(r"\b(application|applications|applied|status)\b", t):
        apps = (await call("list_my_applications", {})).get("result", [])
        return "Your applications:\n" + _lines(
            apps, lambda a: f"{a['job']} at {a['company']}: {a['status'].replace('_', ' ')}"
        )
    if re.search(r"\b(only|prefer|want|looking for)\b", t) and re.search(
        r"remote|hybrid|on-?site|salary|\d+k|full[- ]time|contract", t
    ):
        from app.ai.offline import extract_preferences

        patch = extract_preferences(text).model_dump(exclude_none=True)
        args = {k: v for k, v in patch.items() if k in T.PreferencePatchArgs.model_fields}
        if not args:
            return 'Tell me what to change, e.g. "I only want remote roles paying at least $150k".'
        await call("remember", {"fact": text[:300]})
        res = await call("update_preferences", args)
        if "error" in res:
            return f"I couldn't prepare that change: {res.get('detail', res['error'])}."
        return "I'll remember that. I've also prepared a preferences update. Confirm it below to apply it."
    if m := re.search(r"\b(?:search|find|show|look for)\b(?: me)?(?: some)?\s+(.*)", t):
        q = re.sub(r"\b(jobs?|roles?|positions?)\b", "", m.group(1)).strip(" ?.") or "engineer"
        mode = next((w for w in ("remote", "hybrid", "onsite") if w in t), None)
        jobs = (
            await call("search_jobs", {"query": q, **({"work_mode": mode} if mode else {})})
        ).get("result", [])
        return f'Jobs matching "{q}":\n' + _lines(
            jobs, lambda j: f"**{j['title']}** at {j['company']} ({j['work_mode']})"
        )
    if re.search(r"\b(profile|about me|my skills)\b", t):
        p = (await call("get_my_profile", {})).get("result", {})
        missing = ", ".join(p.get("missing", [])) or "nothing"
        return (
            f"Your profile is {p.get('completeness', 0)}% complete ({p.get('years', 0)} years, "
            f"skills: {', '.join(p.get('skills', [])[:8]) or 'none yet'}). Still missing: {missing}."
        )
    recs = (await call("get_recommendations", {"limit": 5})).get("result", [])
    if recs:
        return "Here are your best matches right now:\n" + _lines(
            recs,
            lambda r: (
                f"**{r['title']}** at {r['company']}: {_pct(r['score'])} ({r['band']}). "
                + (r["highlights"][0] if r["highlights"] else "")
            ),
        )
    return (
        "I can recommend jobs, explain matches, find skill gaps, track applications and update your "
        'preferences. Try "what should I learn next?" or "find remote data jobs".'
    )


async def _recruiter_offline(t: str, text: str, call: Any) -> str:
    jobs = (await call("list_my_jobs", {})).get("result", [])

    def find_job() -> dict[str, Any] | None:
        words = set(re.findall(r"[a-z]{3,}", t))
        scored = [(len(words & set(re.findall(r"[a-z]{3,}", j["title"].lower()))), j) for j in jobs]
        scored = [s for s in scored if s[0] > 0]
        return max(scored, key=lambda s: s[0])[1] if scored else None

    if m := re.search(r"\b(?:move|shortlist|reject|advance)\b\s+(.+?)(?:\s+to\s+(\w+))?$", t):
        target = m.group(2) or next((w for w in ("shortlist", "reject") if w in t), None)
        stage = _STAGE_WORDS.get(target or "")
        if not stage:
            return 'Which stage? e.g. "move Ari to interview".'
        apps = (await call("list_applications", {})).get("result", [])
        name = m.group(1).strip()
        hit = next((a for a in apps if name and name.split()[0] in a["candidate"].lower()), None)
        if hit is None:
            return f'I couldn\'t find an application for "{name}".'
        args: dict[str, Any] = {"application_id": hit["application_id"], "to_stage": stage}
        if stage == "rejected":
            args["reason_code"] = "other"
        res = await call("move_application_stage", args)
        if "error" in res:
            return f"I couldn't prepare that: {res.get('detail', res['error'])}."
        return f"Prepared: **{res['preview']['title']}**. Confirm it below."
    if re.search(r"\b(pipeline|funnel|stats|how many)\b", t):
        job = find_job()
        stats = (await call("pipeline_stats", {"job_id": job["id"]} if job else {})).get(
            "result", {}
        )
        stages = ", ".join(f"{k}: {v}" for k, v in stats.get("stages", {}).items())
        return f"Pipeline{' for ' + job['title'] if job else ''}: {stages}; rejected {stats.get('rejected', 0)}."
    if re.search(r"\b(best|top|rank|recommend|match)\b", t) or ("candidates" in t and find_job()):
        job = find_job() or next((j for j in jobs if j["status"] == "published"), None)
        if job is None:
            return "Publish a job first, then I can rank candidates for it."
        ranked = (await call("rank_candidates_for_job", {"job_id": job["id"]})).get("result", [])
        return f"Top candidates for **{job['title']}**:\n" + _lines(
            ranked,
            lambda c: (
                f"{c['title'] or 'Candidate'}, {c['years']} yrs: {_pct(c.get('score'))}. "
                + (c["highlights"][0] if c.get("highlights") else "")
            ),
        )
    if m := re.search(r"\b(?:find|search|look for)\b\s+(.*)", t):
        q = re.sub(r"\b(candidates?|people|someone)\b", "", m.group(1)).strip(" ?.")
        found = (await call("search_candidates", {"query": q or None})).get("result", [])
        return f'Candidates for "{q}":\n' + _lines(
            found,
            lambda c: (
                f"{c['title'] or 'Candidate'}, {c['years']} yrs, {', '.join(c['skills'][:3])}"
            ),
        )
    if "job" in t:
        return "Your jobs:\n" + _lines(jobs, lambda j: f"{j['title']} ({j['status']})")
    return (
        "I can rank candidates for a job, search talent, summarise your pipeline, draft outreach and "
        'move applications (with your confirmation). Try "top candidates for Backend Engineer".'
    )


# ------------------------------------------------------------------ actions


async def confirm(db: AsyncSession, ctx: RequestContext, action_id: uuid.UUID) -> PendingAction:
    from app.core.enums import ActorType
    from app.modules.audit import service as audit

    action = await db.scalar(
        select(PendingAction)
        .where(PendingAction.id == action_id, PendingAction.user_id == ctx.user_id)
        .with_for_update()
    )
    if action is None:
        raise AppError(404, "not_found", "Action not found")
    if action.status != "pending":
        raise AppError(409, "action_closed", f"This action was already {action.status}")
    if action.expires_at <= datetime.now(UTC):
        action.status = "expired"
        await db.commit()
        raise AppError(409, "action_expired", "This proposal expired. Ask the assistant again.")
    tool = T.REGISTRY[action.tool_name]
    if tool.permission is not None and not ctx.has(tool.permission):
        raise AppError(403, "forbidden", "You no longer have permission for this action")
    args = tool.args.model_validate(action.arguments)
    try:
        result = await tool.run(db, ctx, args)
    except AppError as e:
        await db.rollback()
        failed = await db.get(PendingAction, action_id)
        if failed is not None:
            failed.status, failed.result = "failed", {"error": e.code, "detail": e.detail}
            await db.commit()
        raise
    action = await db.get(PendingAction, action_id)  # services may have committed
    assert action is not None
    action.status, action.executed_at = "confirmed", datetime.now(UTC)
    action.result = {
        "summary": result.summary,
        "data": json.loads(json.dumps(result.data, default=str)),
    }
    if ctx.company_id is not None:
        await audit.record(
            db,
            ctx,
            "agent.action_confirmed",
            target_type="pending_action",
            target_id=action.id,
            metadata={"tool": action.tool_name},
            actor_type=ActorType.agent,
        )
    db.add(
        Message(
            id=uuid7(),
            conversation_id=action.conversation_id,
            user_id=ctx.user_id,
            role="assistant",
            content=f"Done: {result.summary}.",
        )
    )
    await db.commit()
    return action


async def cancel(db: AsyncSession, ctx: RequestContext, action_id: uuid.UUID) -> PendingAction:
    action = await db.scalar(
        select(PendingAction).where(
            PendingAction.id == action_id, PendingAction.user_id == ctx.user_id
        )
    )
    if action is None:
        raise AppError(404, "not_found", "Action not found")
    if action.status != "pending":
        raise AppError(409, "action_closed", f"This action was already {action.status}")
    action.status = "cancelled"
    await db.commit()
    return action
