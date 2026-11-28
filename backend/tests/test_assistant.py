"""Career and recruiter agents: tool use, confirmation of writes, memory, isolation."""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import psycopg
import pytest

from app.ai.llm import ChatReply, FakeLLM, ToolCall, Usage, set_llm_override
from tests.conftest import API, OWNER_DSN, TEST_DB, Actors, ClientFactory, make_job, register

A = f"{API}/assistant"
ME = f"{API}/candidates/me"


def events(r: httpx.Response) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for block in r.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines:
            out.append((lines["event"], json.loads(lines.get("data", "{}"))))
    return out


async def say(c: httpx.AsyncClient, conv_id: str, text: str) -> list[tuple[str, dict[str, Any]]]:
    r = await c.post(f"{A}/conversations/{conv_id}/messages", json={"content": text})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return events(r)


@pytest.fixture
def fake() -> Iterator[FakeLLM]:
    f = FakeLLM()
    set_llm_override(f)
    yield f
    set_llm_override(None)


@pytest.fixture
async def world(actors: Actors, make_client: ClientFactory) -> dict[str, Any]:
    job = await make_job(
        actors.recruiter_a,
        title="Senior Backend Engineer",
        publish=True,
        skills=[{"name": "Python"}, {"name": "PostgreSQL"}],
    )
    cand = await make_client()
    await register(cand, "candidate", full_name="Ari Agent")
    await cand.put(
        f"{ME}/skills", json=[{"name": "Python", "years": 5}, {"name": "PostgreSQL", "years": 3}]
    )
    await cand.post(
        f"{ME}/experiences",
        json={
            "title": "Backend Engineer",
            "company_name": "X",
            "start_date": "2019-01-01",
            "is_current": True,
        },
    )
    conv = (await cand.post(f"{A}/conversations")).json()
    return {"job": job, "cand": cand, "conv": conv}


async def test_offline_career_agent_recommends_with_tool_events(world: dict[str, Any]) -> None:
    evs = await say(world["cand"], world["conv"]["id"], "What jobs match me?")
    kinds = [k for k, _ in evs]
    assert ("tool.started", {"tool": "get_recommendations"}) in evs
    assert kinds[-1] == "message.completed" and "message.delta" in kinds
    done = evs[-1][1]
    assert (
        done["cards"][0]["title"] == "Senior Backend Engineer" and done["cards"][0]["type"] == "job"
    )
    text = "".join(d["text"] for k, d in evs if k == "message.delta")
    assert "Senior Backend Engineer" in text
    msgs = (await world["cand"].get(f"{A}/conversations/{world['conv']['id']}/messages")).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    convs = (await world["cand"].get(f"{A}/conversations")).json()
    assert convs[0]["title"] == "What jobs match me?"


async def test_write_actions_require_confirmation(world: dict[str, Any], actors: Actors) -> None:
    cand, conv = world["cand"], world["conv"]
    evs = await say(cand, conv["id"], "Please apply to the Senior Backend Engineer role")
    proposed = [d for k, d in evs if k == "action.proposed"]
    assert proposed and proposed[0]["tool"] == "apply_to_job"
    assert "Apply to Senior Backend Engineer" in proposed[0]["preview"]["title"]
    # Nothing happened yet.
    assert (await cand.get(f"{ME}/applications")).json() == []
    action_id = proposed[0]["action_id"]

    # Another user cannot confirm it.
    assert (await actors.candidate.post(f"{A}/actions/{action_id}/confirm")).status_code == 404

    r = await cand.post(f"{A}/actions/{action_id}/confirm")
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    assert len((await cand.get(f"{ME}/applications")).json()) == 1
    assert (await cand.post(f"{A}/actions/{action_id}/confirm")).status_code == 409
    msgs = (await cand.get(f"{A}/conversations/{conv['id']}/messages")).json()
    assert msgs[-1]["content"].startswith("Done:")
    assert any(c.get("status") == "confirmed" for m in msgs for c in (m["cards"] or []))


async def test_expired_and_cancelled_actions(world: dict[str, Any]) -> None:
    cand, conv = world["cand"], world["conv"]
    a1 = next(
        d
        for k, d in await say(cand, conv["id"], "save the Senior Backend Engineer job")
        if k == "action.proposed"
    )
    assert (await cand.post(f"{A}/actions/{a1['action_id']}/cancel")).json()[
        "status"
    ] == "cancelled"
    assert (await cand.post(f"{A}/actions/{a1['action_id']}/confirm")).status_code == 409
    a2 = next(
        d
        for k, d in await say(cand, conv["id"], "save the Senior Backend Engineer job")
        if k == "action.proposed"
    )
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}", autocommit=True) as db:
        db.execute(
            "UPDATE pending_actions SET expires_at = now() - interval '1 minute' WHERE id = %s",
            (a2["action_id"],),
        )
    r = await cand.post(f"{A}/actions/{a2['action_id']}/confirm")
    assert r.status_code == 409 and r.json()["code"] == "action_expired"
    assert (await cand.get(f"{ME}/saved-jobs")).json() == []


async def test_preferences_are_proposed_and_remembered(world: dict[str, Any]) -> None:
    cand, conv = world["cand"], world["conv"]
    evs = await say(cand, conv["id"], "I only want remote roles paying at least $150k")
    proposed = next(d for k, d in evs if k == "action.proposed")
    assert proposed["tool"] == "update_preferences"
    assert (await cand.get(f"{ME}/preferences")).json()["work_modes"] == []
    await cand.post(f"{A}/actions/{proposed['action_id']}/confirm")
    prefs = (await cand.get(f"{ME}/preferences")).json()
    assert prefs["work_modes"] == ["remote"] and prefs["min_salary"] == 150000
    mems = (await cand.get(f"{A}/memories")).json()
    assert "remote" in mems[0]["content"]
    assert (await cand.delete(f"{A}/memories/{mems[0]['id']}")).status_code == 204
    assert (await cand.get(f"{A}/memories")).json() == []


async def test_llm_tool_loop_validates_and_never_executes_writes(
    world: dict[str, Any], fake: FakeLLM
) -> None:
    cand, conv, job = world["cand"], world["conv"], world["job"]
    fake.chat_script = [
        ChatReply(
            None,
            [
                ToolCall("c1", "search_jobs", json.dumps({"query": "backend"})),
                ToolCall("c2", "search_jobs", json.dumps({"query": ""})),  # invalid: min_length
                ToolCall("c3", "move_application_stage", "{}"),  # recruiter tool: not allowed here
                ToolCall("c4", "apply_to_job", json.dumps({"job_id": job["id"]})),
            ],
            Usage(model="fake"),
        ),
        ChatReply(
            "Found a backend role; your application awaits confirmation.", [], Usage(model="fake")
        ),
    ]
    evs = await say(cand, conv["id"], "find backend jobs and apply")
    tools_run = [d["tool"] for k, d in evs if k == "tool.started"]
    assert tools_run == ["search_jobs", "apply_to_job"]
    assert [d["tool"] for k, d in evs if k == "action.proposed"] == ["apply_to_job"]
    assert (await cand.get(f"{ME}/applications")).json() == []  # proposal only
    # The tool results fed back to the model include the validation and scope errors.
    fed = " ".join(call for _, call in fake.calls)
    assert "awaiting_user_confirmation" in fed
    text = "".join(d["text"] for k, d in evs if k == "message.delta")
    assert text.startswith("Found a backend role")


async def test_recruiter_agent_ranks_and_moves_with_confirmation(
    world: dict[str, Any], actors: Actors
) -> None:
    cand = world["cand"]
    await cand.post(f"{API}/applications", json={"job_id": world["job"]["id"]})
    conv = (await actors.recruiter_a.post(f"{A}/conversations")).json()
    assert conv["agent_type"] == "recruiter"
    evs = await say(actors.recruiter_a, conv["id"], "Show the pipeline for Senior Backend Engineer")
    assert ("tool.started", {"tool": "pipeline_stats"}) in evs
    evs = await say(actors.recruiter_a, conv["id"], "move Ari to shortlist")
    proposed = next(d for k, d in evs if k == "action.proposed")
    assert proposed["tool"] == "move_application_stage"
    apps = (await actors.recruiter_a.get(f"{API}/company/applications")).json()
    assert apps[0]["stage"] == "applied"
    r = await actors.recruiter_a.post(f"{A}/actions/{proposed['action_id']}/confirm")
    assert r.status_code == 200
    detail = (await actors.recruiter_a.get(f"{API}/company/applications/{apps[0]['id']}")).json()
    assert detail["stage"] == "shortlisted" and detail["timeline"][-1]["actor_type"] == "agent"
    actions = [
        e["action"] for e in (await actors.admin_a.get(f"{API}/company/audit-logs")).json()["items"]
    ]
    assert "agent.action_confirmed" in actions

    # Another company's recruiter cannot see this conversation or act on it.
    assert (
        await actors.recruiter_b.get(f"{A}/conversations/{conv['id']}/messages")
    ).status_code == 404


async def test_assistant_requires_a_company_for_recruiters(actors: Actors) -> None:
    r = await actors.orphan.post(f"{A}/conversations")
    assert r.status_code == 403 and r.json()["code"] == "assistant_unavailable"


async def test_conversations_are_private(world: dict[str, Any], actors: Actors) -> None:
    conv_id = world["conv"]["id"]
    await say(world["cand"], conv_id, "hello")
    assert (await actors.candidate.get(f"{A}/conversations/{conv_id}/messages")).status_code == 404
    r = await actors.candidate.post(f"{A}/conversations/{conv_id}/messages", json={"content": "hi"})
    assert r.status_code == 404
    assert (await actors.candidate.get(f"{A}/conversations")).json() == []
