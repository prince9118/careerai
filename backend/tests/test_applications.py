"""Applications, pipeline, access grants, contact requests, notifications and analytics."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from tests.conftest import API, PASSWORD, Actors, ClientFactory, make_job, register
from tests.test_candidates import PDF

ME = f"{API}/candidates/me"
CO = f"{API}/company"


async def candidate(
    make_client: ClientFactory,
    name: str = "Ari Applicant",
    discoverable: bool = False,
    resume: bool = True,
) -> tuple[httpx.AsyncClient, dict[str, Any]]:
    c = await make_client()
    me = await register(c, "candidate", full_name=name)
    await c.patch(
        f"{ME}/profile",
        json={
            "headline": "Backend engineer",
            "phone": "+1 555 0123",
            "seniority": "senior",
            "location_country": "US",
        },
    )
    await c.post(
        f"{ME}/experiences",
        json={
            "title": "Backend Engineer",
            "company_name": "Hidden Employer",
            "start_date": "2019-01-01",
            "is_current": True,
        },
    )
    await c.put(
        f"{ME}/skills", json=[{"name": "Python", "years": 6}, {"name": "PostgreSQL", "years": 4}]
    )
    if resume:
        await c.post(f"{ME}/resumes", files={"file": ("ari.pdf", PDF, "application/pdf")})
    if discoverable:
        await c.put(
            f"{ME}/privacy",
            json={
                "visibility": "discoverable",
                "job_search_status": "active",
                "discoverability_consent": True,
            },
        )
    return c, me


async def cid(c: httpx.AsyncClient) -> str:
    return (await c.get(f"{API}/auth/me")).json()["candidate"]["id"]


@pytest.fixture
async def setup(actors: Actors, make_client: ClientFactory) -> dict[str, Any]:
    job = await make_job(
        actors.recruiter_a,
        title="Senior Backend Engineer",
        publish=True,
        skills=[{"name": "Python"}, {"name": "PostgreSQL"}],
    )
    cand, me = await candidate(make_client)
    r = await cand.post(
        f"{API}/applications", json={"job_id": job["id"], "cover_letter": "Hi there!"}
    )
    assert r.status_code == 201, r.text
    return {"job": job, "cand": cand, "me": me, "app": r.json()}


async def test_apply_creates_application_grant_and_notifications(
    setup: dict[str, Any], actors: Actors
) -> None:
    app = setup["app"]
    assert app["status"] == "submitted" and app["job"]["title"] == "Senior Backend Engineer"
    assert app["resume_filename"] == "ari.pdf"
    assert [t["status"] for t in app["timeline"]] == ["submitted"]

    again = await setup["cand"].post(f"{API}/applications", json={"job_id": setup["job"]["id"]})
    assert again.status_code == 409 and again.json()["code"] == "already_applied"

    apps = (await actors.recruiter_a.get(f"{CO}/applications")).json()
    assert len(apps) == 1
    assert apps[0]["candidate"]["full_name"] == "Ari Applicant" and apps[0]["match_score"] > 0.5
    # Other tenants see nothing.
    assert (await actors.recruiter_b.get(f"{CO}/applications")).json() == []
    assert (await actors.recruiter_b.get(f"{CO}/applications/{app['id']}")).status_code == 404

    for c in (actors.admin_a, actors.recruiter_a):
        notes = (await c.get(f"{API}/notifications")).json()
        assert (
            notes[0]["type"] == "application.received"
            and notes[0]["payload"]["candidate_name"] == "Ari Applicant"
        )
    assert (await actors.admin_b.get(f"{API}/notifications")).json() == []

    jobs = (await actors.recruiter_a.get(f"{CO}/jobs")).json()
    assert next(j for j in jobs if j["id"] == setup["job"]["id"])["application_count"] == 1


async def test_cannot_apply_to_drafts(actors: Actors, make_client: ClientFactory) -> None:
    draft = await make_job(actors.recruiter_a)
    c, _ = await candidate(make_client)
    assert (await c.post(f"{API}/applications", json={"job_id": draft["id"]})).status_code == 404


async def test_applying_unlocks_full_profile_for_that_company_only(
    setup: dict[str, Any], actors: Actors
) -> None:
    candidate_id = await cid(setup["cand"])
    r = await actors.recruiter_a.get(f"{CO}/candidates/{candidate_id}")
    assert r.status_code == 200
    view = r.json()
    assert view["access"] == "full" and view["full"]["full_name"] == "Ari Applicant"
    assert view["full"]["experiences"][0]["company_name"] == "Hidden Employer"
    assert view["applications"][0]["job_title"] == "Senior Backend Engineer"
    # The candidate is private: another company cannot see them at all.
    assert (await actors.recruiter_b.get(f"{CO}/candidates/{candidate_id}")).status_code == 404

    detail = (await actors.recruiter_a.get(f"{CO}/applications/{setup['app']['id']}")).json()
    assert (
        detail["snapshot"]["email"].endswith("@example.com")
        and detail["cover_letter"] == "Hi there!"
    )
    assert detail["access_active"] is True
    actions = [e["action"] for e in (await actors.admin_a.get(f"{CO}/audit-logs")).json()["items"]]
    assert "candidate.profile_viewed" in actions


async def test_pipeline_lifecycle(setup: dict[str, Any], actors: Actors) -> None:
    aid = setup["app"]["id"]
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "hired"}
    )
    assert r.status_code == 409 and r.json()["code"] == "invalid_transition"
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "withdrawn"}
    )
    assert r.status_code == 403

    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "screening"}
    )
    assert r.status_code == 200 and r.json()["stage"] == "screening"
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "shortlisted"}
    )
    assert r.json()["allowed_transitions"] == ["interviewing", "offer", "rejected"]

    when = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/interviews",
        json={
            "kind": "technical",
            "scheduled_at": when,
            "location_or_link": "https://meet.example.com/x",
        },
    )
    assert r.status_code == 201 and r.json()["round"] == 1
    detail = (await actors.recruiter_a.get(f"{CO}/applications/{aid}")).json()
    assert detail["stage"] == "interviewing"  # scheduling moves the candidate forward
    iv_id = detail["interviews"][0]["id"]
    r = await actors.recruiter_a.patch(
        f"{CO}/interviews/{iv_id}",
        json={"status": "completed", "outcome": "pass", "feedback": "Strong system design"},
    )
    assert r.json()["outcome"] == "pass"
    await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/notes", json={"body": "Great culture add"}
    )

    await actors.recruiter_a.post(f"{CO}/applications/{aid}/transition", json={"to_stage": "offer"})
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "hired"}
    )
    detail = r.json()
    assert detail["stage"] == "hired" and detail["allowed_transitions"] == []
    assert [e["to_stage"] for e in detail["timeline"]] == [
        "applied",
        "screening",
        "shortlisted",
        "interviewing",
        "offer",
        "hired",
    ]
    assert detail["notes"][0]["body"] == "Great culture add"

    # The candidate sees coarse statuses, interviews, and never internal notes.
    mine = (await setup["cand"].get(f"{ME}/applications/{aid}")).json()
    assert mine["status"] == "hired"
    assert [t["status"] for t in mine["timeline"]] == [
        "submitted",
        "in_review",
        "interviewing",
        "offer",
        "hired",
    ]
    raw = (await setup["cand"].get(f"{ME}/applications")).text
    assert "Great culture add" not in raw and "Strong system design" not in raw
    types = [n["type"] for n in (await setup["cand"].get(f"{API}/notifications")).json()]
    assert "interview.scheduled" in types and types.count("application.status_changed") >= 3

    actions = [e["action"] for e in (await actors.admin_a.get(f"{CO}/audit-logs")).json()["items"]]
    assert actions.count("application.stage_changed") == 5 and "interview.scheduled" in actions


async def test_reject_needs_reason_and_reopen_is_admin_only(
    setup: dict[str, Any], actors: Actors
) -> None:
    aid = setup["app"]["id"]
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "rejected"}
    )
    assert r.status_code == 422
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition",
        json={"to_stage": "rejected", "reason_code": "skills", "reason_text": "Needs Go"},
    )
    assert r.json()["rejection_reason"] == "skills"
    assert (await setup["cand"].get(f"{ME}/applications/{aid}")).json()["status"] == "not_selected"
    assert "Needs Go" not in (await setup["cand"].get(f"{ME}/applications/{aid}")).text
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "screening"}
    )
    assert r.status_code == 403
    r = await actors.admin_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "screening"}
    )
    assert r.status_code == 200 and r.json()["rejection_reason"] is None


async def test_withdraw_and_revoke_access(setup: dict[str, Any], actors: Actors) -> None:
    aid, cand = setup["app"]["id"], setup["cand"]
    candidate_id = await cid(cand)
    r = await cand.post(f"{ME}/applications/{aid}/withdraw", json={"revoke_access": True})
    assert r.status_code == 204
    assert (await cand.post(f"{ME}/applications/{aid}/withdraw", json={})).status_code == 409
    r = await actors.recruiter_a.post(
        f"{CO}/applications/{aid}/transition", json={"to_stage": "screening"}
    )
    assert r.status_code == 409
    # Access to the live profile is gone; the submitted snapshot stays.
    assert (await actors.recruiter_a.get(f"{CO}/candidates/{candidate_id}")).status_code == 404
    detail = (await actors.recruiter_a.get(f"{CO}/applications/{aid}")).json()
    assert detail["access_active"] is False and detail["snapshot"]["full_name"] == "Ari Applicant"
    assert (await cand.get(f"{ME}/access-grants")).json() == []


async def test_company_resume_access_rules(setup: dict[str, Any], actors: Actors) -> None:
    cand = setup["cand"]
    candidate_id = await cid(cand)
    detail = (await actors.recruiter_a.get(f"{CO}/applications/{setup['app']['id']}")).json()
    rid = detail["resume_id"]
    r = await actors.recruiter_a.get(f"{CO}/candidates/{candidate_id}/resumes/{rid}/file")
    assert r.status_code == 200 and r.content == PDF
    assert (
        await actors.recruiter_b.get(f"{CO}/candidates/{candidate_id}/resumes/{rid}/file")
    ).status_code == 404
    # A second, non-primary resume that was never submitted stays private.
    other = (
        await cand.post(f"{ME}/resumes", files={"file": ("private.pdf", PDF, "application/pdf")})
    ).json()
    assert (
        await actors.recruiter_a.get(f"{CO}/candidates/{candidate_id}/resumes/{other['id']}/file")
    ).status_code == 404
    # After revoking the grant, the submitted resume remains available to the company.
    for g in (await cand.get(f"{ME}/access-grants")).json():
        await cand.delete(f"{ME}/access-grants/{g['id']}")
    assert (
        await actors.recruiter_a.get(f"{CO}/candidates/{candidate_id}/resumes/{rid}/file")
    ).status_code == 200
    actions = [e["action"] for e in (await actors.admin_a.get(f"{CO}/audit-logs")).json()["items"]]
    assert "candidate.resume_accessed" in actions
    # Deleting a resume attached to an open application needs confirmation.
    r = await cand.delete(f"{ME}/resumes/{rid}")
    assert r.status_code == 409 and r.json()["code"] == "resume_in_use"
    assert (await cand.delete(f"{ME}/resumes/{rid}", params={"force": True})).status_code == 204


async def test_bulk_transition(actors: Actors, make_client: ClientFactory) -> None:
    job = await make_job(actors.recruiter_a, publish=True)
    ids = []
    for i in range(3):
        c, _ = await candidate(make_client, name=f"Bulk {i}", resume=False)
        ids.append((await c.post(f"{API}/applications", json={"job_id": job["id"]})).json()["id"])
    await actors.recruiter_a.post(
        f"{CO}/applications/{ids[0]}/transition",
        json={"to_stage": "rejected", "reason_code": "other"},
    )
    r = await actors.recruiter_a.post(
        f"{CO}/applications/bulk-transition", json={"application_ids": ids, "to_stage": "screening"}
    )
    out = r.json()
    assert set(out["succeeded"]) == set(ids[1:])
    assert out["failed"][0]["id"] == ids[0] and out["failed"][0]["code"] == "forbidden"
    stages = {
        a["id"]: a["stage"] for a in (await actors.recruiter_a.get(f"{CO}/applications")).json()
    }
    assert stages[ids[1]] == stages[ids[2]] == "screening" and stages[ids[0]] == "rejected"


async def test_contact_request_flow(actors: Actors, make_client: ClientFactory) -> None:
    job = await make_job(actors.recruiter_a, publish=True)
    cand, _ = await candidate(make_client, name="Disco Verable", discoverable=True)
    private, _ = await candidate(make_client, name="Private Pat")
    candidate_id = await cid(cand)
    assert (await actors.recruiter_a.get(f"{CO}/candidates/{candidate_id}")).json()[
        "access"
    ] == "anonymous"

    body = {"job_id": job["id"], "message": "We'd love to talk about our backend role."}
    r = await actors.recruiter_a.post(f"{CO}/candidates/{candidate_id}/contact-requests", json=body)
    assert r.status_code == 201
    r = await actors.recruiter_a.post(f"{CO}/candidates/{candidate_id}/contact-requests", json=body)
    assert r.status_code == 409 and r.json()["code"] == "already_pending"
    r = await actors.recruiter_a.post(
        f"{CO}/candidates/{await cid(private)}/contact-requests", json=body
    )
    assert r.status_code == 404

    reqs = (await cand.get(f"{ME}/contact-requests")).json()
    assert reqs[0]["company_name"] == "Company A" and reqs[0]["status"] == "pending"
    assert (await cand.post(f"{ME}/contact-requests/{reqs[0]['id']}/accept")).status_code == 204
    assert (await cand.post(f"{ME}/contact-requests/{reqs[0]['id']}/decline")).status_code == 409
    view = (await actors.recruiter_a.get(f"{CO}/candidates/{candidate_id}")).json()
    assert view["access"] == "full" and view["full"]["full_name"] == "Disco Verable"
    assert (await actors.recruiter_a.get(f"{API}/notifications")).json()[0][
        "type"
    ] == "contact_request.accepted"
    grants = (await cand.get(f"{ME}/access-grants")).json()
    assert grants[0]["source"] == "contact_request"


async def test_analytics(setup: dict[str, Any], actors: Actors, make_client: ClientFactory) -> None:
    aid = setup["app"]["id"]
    for stage in ("screening", "shortlisted"):
        await actors.recruiter_a.post(
            f"{CO}/applications/{aid}/transition", json={"to_stage": stage}
        )
    other, _ = await candidate(make_client, name="Second", resume=False)
    a2 = (await other.post(f"{API}/applications", json={"job_id": setup["job"]["id"]})).json()["id"]
    await actors.recruiter_a.post(
        f"{CO}/applications/{a2}/transition",
        json={"to_stage": "rejected", "reason_code": "experience"},
    )

    f = (await actors.recruiter_a.get(f"{CO}/analytics/funnel")).json()
    counts = {s["stage"]: s["count"] for s in f["stages"]}
    assert counts["applied"] == 2 and counts["screening"] == 1 and counts["shortlisted"] == 1
    assert counts["hired"] == 0
    assert f["rejection_reasons"] == {"experience": 1} and f["sources"] == {"applied": 2}
    o = (await actors.recruiter_a.get(f"{CO}/analytics/overview")).json()
    assert o["total_applications"] == 2 and o["active_pipeline"] == 1 and o["open_jobs"] == 1
    assert sum(w["count"] for w in o["applications_by_week"]) == 2
    j = (await actors.recruiter_a.get(f"{CO}/analytics/jobs")).json()
    assert j[0]["total"] == 2 and j[0]["by_stage"] == {"shortlisted": 1, "rejected": 1}
    assert (await actors.recruiter_b.get(f"{CO}/analytics/funnel")).json()["stages"][0][
        "count"
    ] == 0


async def test_account_deletion_tombstones_applications(
    setup: dict[str, Any], actors: Actors
) -> None:
    assert (
        await setup["cand"].post(f"{ME}/delete", json={"password": PASSWORD})
    ).status_code == 204
    apps = (await actors.recruiter_a.get(f"{CO}/applications")).json()
    assert len(apps) == 1 and apps[0]["candidate"]["full_name"] == "Deleted candidate"
    assert apps[0]["candidate"]["candidate_id"] is None
    detail = (await actors.recruiter_a.get(f"{CO}/applications/{setup['app']['id']}")).json()
    assert detail["cover_letter"] is None and "email" not in detail["snapshot"]


async def test_notifications_mark_read(setup: dict[str, Any], actors: Actors) -> None:
    notes = (await actors.recruiter_a.get(f"{API}/notifications", params={"unread": True})).json()
    assert notes
    await actors.recruiter_a.post(f"{API}/notifications/read", json={"all": True})
    assert (
        await actors.recruiter_a.get(f"{API}/notifications", params={"unread": True})
    ).json() == []
