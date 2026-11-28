"""Authorization matrix for every company-scoped route.

Adding a /company route without an entry here fails ``test_matrix_covers_every_company_route``,
so new endpoints cannot ship without an explicit access decision and tests.
"""

from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from tests.conftest import API, Actors, make_application, make_job

ADMIN, RECRUITER = "admin", "recruiter"

# (method, path) -> (minimum role, request body or None)
COMPANY_ROUTES: dict[tuple[str, str], tuple[str, dict[str, Any] | None]] = {
    ("GET", "/company/profile"): (RECRUITER, None),
    ("PATCH", "/company/profile"): (ADMIN, {"description": "x"}),
    ("GET", "/company/members"): (RECRUITER, None),
    ("PATCH", "/company/members/{user_id}"): (ADMIN, {"role": "recruiter"}),
    ("DELETE", "/company/members/{user_id}"): (ADMIN, None),
    ("GET", "/company/invitations"): (ADMIN, None),
    ("POST", "/company/invitations"): (ADMIN, {"email": "matrix@example.com"}),
    ("DELETE", "/company/invitations/{invitation_id}"): (ADMIN, None),
    ("GET", "/company/audit-logs"): (ADMIN, None),
    ("GET", "/company/jobs"): (RECRUITER, None),
    ("POST", "/company/jobs"): (RECRUITER, {"title": "Matrix job"}),
    ("GET", "/company/jobs/{job_id}"): (RECRUITER, None),
    ("PATCH", "/company/jobs/{job_id}"): (RECRUITER, {"title": "Renamed"}),
    ("PUT", "/company/jobs/{job_id}/requirements"): (RECRUITER, {"skills": [{"name": "Python"}]}),
    ("POST", "/company/jobs/{job_id}/publish"): (RECRUITER, None),
    ("POST", "/company/jobs/{job_id}/close"): (RECRUITER, None),
    ("POST", "/company/jobs/{job_id}/archive"): (ADMIN, None),
    ("DELETE", "/company/jobs/{job_id}"): (ADMIN, None),
    ("POST", "/company/jobs/generate-description"): (RECRUITER, {"title": "Matrix role"}),
    ("POST", "/company/jobs/{job_id}/extract-requirements"): (RECRUITER, None),
    ("GET", "/company/jobs/{job_id}/recommended-candidates"): (RECRUITER, None),
    ("POST", "/company/talent/search"): (RECRUITER, {}),
    ("GET", "/company/candidates/{candidate_id}"): (RECRUITER, None),
    ("GET", "/company/applications"): (RECRUITER, None),
    ("GET", "/company/applications/{application_id}"): (RECRUITER, None),
    # The fixture schedules an interview, so the application is already "interviewing".
    ("POST", "/company/applications/{application_id}/transition"): (
        RECRUITER,
        {"to_stage": "offer"},
    ),
    ("POST", "/company/applications/bulk-transition"): (
        RECRUITER,
        {"application_ids": ["00000000-0000-7000-8000-000000000000"], "to_stage": "screening"},
    ),
    ("POST", "/company/applications/{application_id}/notes"): (RECRUITER, {"body": "Matrix note"}),
    ("POST", "/company/applications/{application_id}/interviews"): (
        RECRUITER,
        {"kind": "screen", "scheduled_at": "2030-01-01T10:00:00Z"},
    ),
    ("PATCH", "/company/interviews/{interview_id}"): (RECRUITER, {"feedback": "ok"}),
    ("GET", "/company/interviews"): (RECRUITER, None),
    ("POST", "/company/candidates/{candidate_id}/contact-requests"): (
        RECRUITER,
        {"message": "Hello from the matrix test"},
    ),
    ("GET", "/company/contact-requests"): (RECRUITER, None),
    ("GET", "/company/candidates/{candidate_id}/resumes/{resume_id}/file"): (RECRUITER, None),
    ("GET", "/company/analytics/overview"): (RECRUITER, None),
    ("GET", "/company/analytics/funnel"): (RECRUITER, None),
    ("GET", "/company/analytics/jobs"): (RECRUITER, None),
    # AI tools
    ("POST", "/company/jobs/{job_id}/candidates/{candidate_id}/match-explanation"): (
        RECRUITER,
        None,
    ),
    ("POST", "/company/applications/{application_id}/ai-brief"): (RECRUITER, None),
    ("POST", "/company/applications/{application_id}/interview-questions"): (RECRUITER, None),
    ("POST", "/company/candidates/{candidate_id}/outreach-draft"): (
        RECRUITER,
        {"job_id": "00000000-0000-7000-8000-000000000000"},
    ),
}


def _company_routes(app: FastAPI) -> set[tuple[str, str]]:
    found = set()
    for path, ops in app.openapi()["paths"].items():
        if path.startswith(f"{API}/company/"):
            found |= {(method.upper(), path.removeprefix(API)) for method in ops}
    return found


def test_matrix_covers_every_company_route(app: FastAPI) -> None:
    assert _company_routes(app) == set(COMPANY_ROUTES)


async def _fill(path: str, actors: Actors, tenant: str) -> str:
    """Substitute path params with real ids belonging to the given tenant."""
    admin = actors.admin_a if tenant == "a" else actors.admin_b
    me = actors.recruiter_a_me if tenant == "a" else actors.recruiter_b_me
    if "{user_id}" in path:
        path = path.replace("{user_id}", me["id"])
    if "{candidate_id}" in path:
        import uuid as _uuid

        path = path.replace("{candidate_id}", str(_uuid.uuid4()))
    if "{resume_id}" in path:
        import uuid as _uuid

        path = path.replace("{resume_id}", str(_uuid.uuid4()))
    if "{application_id}" in path or "{interview_id}" in path:
        app_id, interview_id = await make_application(admin, tenant)
        path = path.replace("{application_id}", app_id).replace("{interview_id}", interview_id)
    if "{job_id}" in path:
        job = await make_job(admin, publish=path.endswith("/close"))
        path = path.replace("{job_id}", job["id"])
    if "{invitation_id}" in path:
        r = await admin.post(
            f"{API}/company/invitations", json={"email": f"pending-{tenant}@example.com"}
        )
        path = path.replace("{invitation_id}", r.json()["id"])
    return path


async def _call(
    c: httpx.AsyncClient, method: str, path: str, body: dict[str, Any] | None
) -> httpx.Response:
    return await c.request(method, f"{API}{path}", json=body)


ROUTES = sorted(COMPANY_ROUTES)
ids: Callable[[tuple[str, str]], str] = lambda r: f"{r[0]} {r[1]}"  # noqa: E731


@pytest.mark.parametrize("route", ROUTES, ids=ids)
async def test_anonymous_gets_401(route: tuple[str, str], actors: Actors) -> None:
    method, path = route
    r = await _call(actors.anon, method, await _fill(path, actors, "a"), COMPANY_ROUTES[route][1])
    assert r.status_code == 401


@pytest.mark.parametrize("route", ROUTES, ids=ids)
async def test_candidate_gets_403(route: tuple[str, str], actors: Actors) -> None:
    method, path = route
    r = await _call(
        actors.candidate, method, await _fill(path, actors, "a"), COMPANY_ROUTES[route][1]
    )
    assert r.status_code == 403 and r.json()["code"] == "company_only"


@pytest.mark.parametrize("route", ROUTES, ids=ids)
async def test_company_account_without_company_gets_403(
    route: tuple[str, str], actors: Actors
) -> None:
    method, path = route
    r = await _call(actors.orphan, method, await _fill(path, actors, "a"), COMPANY_ROUTES[route][1])
    assert r.status_code == 403 and r.json()["code"] == "no_company"


@pytest.mark.parametrize("route", [r for r in ROUTES if COMPANY_ROUTES[r][0] == ADMIN], ids=ids)
async def test_recruiter_gets_403_on_admin_routes(route: tuple[str, str], actors: Actors) -> None:
    method, path = route
    r = await _call(
        actors.recruiter_a, method, await _fill(path, actors, "a"), COMPANY_ROUTES[route][1]
    )
    assert r.status_code == 403 and r.json()["code"] == "forbidden"


@pytest.mark.parametrize("route", [r for r in ROUTES if "{" in r[1]], ids=ids)
async def test_cross_tenant_ids_return_404(route: tuple[str, str], actors: Actors) -> None:
    """Admin of A addressing B's resources must not learn they exist."""
    method, path = route
    r = await _call(
        actors.admin_a, method, await _fill(path, actors, "b"), COMPANY_ROUTES[route][1]
    )
    assert r.status_code == 404, r.text
    # And B's resource is untouched.
    members_b = (await actors.admin_b.get(f"{API}/company/members")).json()
    assert actors.recruiter_b_me["id"] in {m["user_id"] for m in members_b}


@pytest.mark.parametrize("route", ROUTES, ids=ids)
async def test_allowed_role_succeeds(route: tuple[str, str], actors: Actors) -> None:
    method, path = route
    role, body = COMPANY_ROUTES[route]
    c = actors.admin_a if role == ADMIN else actors.recruiter_a
    r = await _call(c, method, await _fill(path, actors, "a"), body)
    if "{candidate_id}" in path:
        assert r.status_code == 404, r.text  # authorised, but no such visible candidate
        return
    if route == ("POST", "/company/applications/bulk-transition"):
        assert r.status_code == 200 and r.json()["failed"], r.text  # unknown id fails per item
        return
    assert r.status_code < 300, r.text


async def test_company_data_is_scoped_to_caller(actors: Actors) -> None:
    a = (await actors.recruiter_a.get(f"{API}/company/profile")).json()
    b = (await actors.recruiter_b.get(f"{API}/company/profile")).json()
    assert a["id"] == actors.company_a["id"] and b["id"] == actors.company_b["id"]
    members_a = {m["user_id"] for m in (await actors.admin_a.get(f"{API}/company/members")).json()}
    assert actors.recruiter_b_me["id"] not in members_a
