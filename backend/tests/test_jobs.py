import uuid

import httpx
import pytest

from tests.conftest import API, Actors, ClientFactory, make_job, register

CO = f"{API}/company/jobs"


async def test_job_lifecycle(actors: Actors) -> None:
    r = await actors.recruiter_a.post(
        CO,
        json={
            "title": "Senior Backend Engineer",
            "work_mode": "hybrid",
            "location_city": "Berlin",
            "location_country": "de",
            "seniority": "senior",
            "min_years": 5,
            "max_years": 10,
            "salary_min": 90000,
            "salary_max": 120000,
            "salary_currency": "EUR",
        },
    )
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["status"] == "draft" and job["location_country"] == "DE"
    assert job["created_by_name"]
    jid = job["id"]

    # Publishing needs confirmed requirements and a description.
    r = await actors.recruiter_a.post(f"{CO}/{jid}/publish")
    assert r.status_code == 409 and r.json()["code"] == "requirements_unconfirmed"
    r = await actors.recruiter_a.put(
        f"{CO}/{jid}/requirements",
        json={
            "skills": [
                {"name": "python", "min_years": 4},
                {"name": "k8s", "importance": "preferred"},
            ]
        },
    )
    assert r.status_code == 200
    reqs = {s["name"]: s for s in r.json()["requirements"]}
    assert set(reqs) == {"Python", "Kubernetes"} and reqs["Python"]["min_years"] == 4
    r = await actors.recruiter_a.post(f"{CO}/{jid}/publish")
    assert r.status_code == 409 and r.json()["code"] == "description_required"

    await actors.recruiter_a.patch(f"{CO}/{jid}", json={"description_md": "x" * 60})
    r = await actors.recruiter_a.post(f"{CO}/{jid}/publish")
    assert r.status_code == 200 and r.json()["status"] == "published"
    assert r.json()["published_at"]

    # Close, reopen (publish again), archive.
    assert (await actors.recruiter_a.post(f"{CO}/{jid}/close")).json()["status"] == "closed"
    assert (await actors.recruiter_a.post(f"{CO}/{jid}/close")).status_code == 409
    assert (await actors.recruiter_a.post(f"{CO}/{jid}/publish")).json()["status"] == "published"
    assert (await actors.recruiter_a.post(f"{CO}/{jid}/archive")).status_code == 403  # admin only
    assert (await actors.admin_a.post(f"{CO}/{jid}/archive")).json()["status"] == "archived"
    r = await actors.recruiter_a.patch(f"{CO}/{jid}", json={"title": "Nope"})
    assert r.status_code == 409 and r.json()["code"] == "job_archived"

    # Archived jobs are hidden from the default list.
    assert jid not in {j["id"] for j in (await actors.recruiter_a.get(CO)).json()}
    archived = (await actors.recruiter_a.get(CO, params={"status": "archived"})).json()
    assert [j["id"] for j in archived] == [jid]

    actions = [
        e["action"] for e in (await actors.admin_a.get(f"{API}/company/audit-logs")).json()["items"]
    ]
    for a in (
        "job.created",
        "job.requirements_confirmed",
        "job.published",
        "job.closed",
        "job.archived",
    ):
        assert a in actions


async def test_job_validation(actors: Actors) -> None:
    r = await actors.recruiter_a.post(CO, json={"title": "X", "min_years": 5, "max_years": 2})
    assert r.status_code == 422
    r = await actors.recruiter_a.post(
        CO, json={"title": "Valid", "salary_min": 10, "salary_max": 5}
    )
    assert r.status_code == 422
    job = await make_job(actors.recruiter_a)
    r = await actors.recruiter_a.put(
        f"{CO}/{job['id']}/requirements",
        json={"skills": [{"name": "Go", "importance": "preferred"}]},
    )
    assert r.status_code == 422 and r.json()["code"] == "required_skill_missing"
    # Partial update cannot invert an existing range.
    await actors.recruiter_a.patch(f"{CO}/{job['id']}", json={"min_years": 3, "max_years": 6})
    r = await actors.recruiter_a.patch(f"{CO}/{job['id']}", json={"min_years": 9})
    assert r.status_code == 422


async def test_only_drafts_can_be_deleted(actors: Actors) -> None:
    draft = await make_job(actors.admin_a)
    live = await make_job(actors.admin_a, publish=True)
    assert (await actors.admin_a.delete(f"{CO}/{draft['id']}")).status_code == 204
    r = await actors.admin_a.delete(f"{CO}/{live['id']}")
    assert r.status_code == 409 and r.json()["code"] == "not_a_draft"


async def test_public_search_shows_only_published(actors: Actors) -> None:
    await make_job(actors.recruiter_a, title="Draft Data Engineer")
    live = await make_job(
        actors.recruiter_a,
        title="Staff Data Engineer",
        publish=True,
        location_country="US",
        salary_min=150000,
        salary_max=180000,
    )
    hidden_salary = await make_job(
        actors.recruiter_b,
        title="ML Engineer",
        publish=True,
        salary_min=1,
        salary_max=2,
        salary_visible=False,
    )

    r = await actors.anon.get(f"{API}/jobs")
    assert r.status_code == 200
    items = {j["id"]: j for j in r.json()["items"]}
    assert set(items) == {live["id"], hidden_salary["id"]}
    assert items[live["id"]]["salary"]["min"] == 150000
    assert items[live["id"]]["company"]["name"] == "Company A"
    assert items[live["id"]]["skills"] == ["Python"]
    assert items[hidden_salary["id"]]["salary"] is None

    assert [
        j["id"]
        for j in (await actors.anon.get(f"{API}/jobs", params={"q": "staff"})).json()["items"]
    ] == [live["id"]]
    assert (await actors.anon.get(f"{API}/jobs", params={"country": "de"})).json()["items"] == []
    by_company = (
        await actors.anon.get(f"{API}/jobs", params={"company": actors.company_b["slug"]})
    ).json()
    assert [j["id"] for j in by_company["items"]] == [hidden_salary["id"]]

    detail = (await actors.anon.get(f"{API}/jobs/{live['id']}")).json()
    assert detail["description_md"].startswith("We are hiring")
    assert {r["name"] for r in detail["requirements"]} == {"Python", "PostgreSQL"}


async def test_drafts_are_invisible_publicly_and_to_other_companies(actors: Actors) -> None:
    draft = await make_job(actors.recruiter_a)
    assert (await actors.anon.get(f"{API}/jobs/{draft['id']}")).status_code == 404
    assert (await actors.recruiter_b.get(f"{CO}/{draft['id']}")).status_code == 404
    live = await make_job(actors.recruiter_a, publish=True)
    # Even published jobs are only editable by their own company.
    assert (
        await actors.recruiter_b.patch(f"{CO}/{live['id']}", json={"title": "Hijacked"})
    ).status_code == 404
    assert live["id"] not in {j["id"] for j in (await actors.recruiter_b.get(CO)).json()}


async def test_public_search_pagination(actors: Actors) -> None:
    ids = [
        (await make_job(actors.recruiter_a, title=f"Job {i}", publish=True))["id"] for i in range(5)
    ]
    page1 = (await actors.anon.get(f"{API}/jobs", params={"limit": 2})).json()
    page2 = (
        await actors.anon.get(f"{API}/jobs", params={"limit": 2, "cursor": page1["next_cursor"]})
    ).json()
    page3 = (
        await actors.anon.get(f"{API}/jobs", params={"limit": 2, "cursor": page2["next_cursor"]})
    ).json()
    seen = [j["id"] for p in (page1, page2, page3) for j in p["items"]]
    assert sorted(seen) == sorted(ids) and len(set(seen)) == 5
    assert page3["next_cursor"] is None


@pytest.fixture
async def candidate(make_client: ClientFactory) -> httpx.AsyncClient:
    c = await make_client()
    await register(c, "candidate")
    return c


async def test_saved_jobs(candidate: httpx.AsyncClient, actors: Actors) -> None:
    live = await make_job(actors.recruiter_a, publish=True)
    draft = await make_job(actors.recruiter_a)
    me = f"{API}/candidates/me/saved-jobs"
    assert (await candidate.put(f"{me}/{live['id']}")).status_code == 204
    assert (await candidate.put(f"{me}/{live['id']}")).status_code == 204  # idempotent
    assert (await candidate.put(f"{me}/{draft['id']}")).status_code == 404
    assert (await candidate.put(f"{me}/{uuid.uuid4()}")).status_code == 404
    saved = (await candidate.get(me)).json()
    assert [j["id"] for j in saved] == [live["id"]] and saved[0]["saved"] is True
    listing = (await candidate.get(f"{API}/jobs")).json()["items"]
    assert next(j for j in listing if j["id"] == live["id"])["saved"] is True
    assert (await candidate.delete(f"{me}/{live['id']}")).status_code == 204
    assert (await candidate.get(me)).json() == []
