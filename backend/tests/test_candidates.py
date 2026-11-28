import io
import uuid
import zipfile
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.modules.candidates.service import merged_years
from tests.conftest import API, PASSWORD, Actors, ClientFactory, register

ME = f"{API}/candidates/me"

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    return buf.getvalue()


@pytest.fixture
async def cand(make_client: ClientFactory) -> httpx.AsyncClient:
    c = await make_client()
    await register(c, "candidate", full_name="Casey Candidate")
    return c


# ------------------------------------------------------------------ unit


def test_merged_years_counts_overlaps_once() -> None:
    today = date(2026, 1, 1)
    periods: list[tuple[date, date | None]] = [
        (date(2020, 1, 1), date(2022, 1, 1)),
        (date(2021, 1, 1), date(2023, 1, 1)),  # overlaps the first
        (date(2024, 1, 1), None),  # current
    ]
    assert merged_years(periods, today) == 5.0
    assert merged_years([], today) == 0.0


# ------------------------------------------------------------------ profile


async def test_profile_update_and_completeness(cand: httpx.AsyncClient) -> None:
    r = await cand.get(f"{ME}/profile")
    assert r.status_code == 200
    body = r.json()
    assert body["completeness"] == 0 and "headline" in body["completeness_missing"]

    r = await cand.patch(
        f"{ME}/profile",
        json={
            "headline": "Backend engineer",
            "summary": "I build APIs.",
            "location_city": "Austin",
            "location_country": "us",
            "seniority": "senior",
            "links": [{"label": "GitHub", "url": "https://github.com/casey"}],
            "full_name": "Casey C.",
        },
    )
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["location_country"] == "US" and p["full_name"] == "Casey C."
    assert p["completeness"] == 35  # headline 15 + summary 10 + location 10
    assert (await cand.get(f"{API}/auth/me")).json()["full_name"] == "Casey C."


async def test_profile_validation(cand: httpx.AsyncClient) -> None:
    r = await cand.patch(
        f"{ME}/profile", json={"links": [{"label": "x", "url": "javascript:alert(1)"}]}
    )
    assert r.status_code == 422
    r = await cand.patch(f"{ME}/profile", json={"phone": "<script>"})
    assert r.status_code == 422


async def test_experience_crud_updates_total_years(cand: httpx.AsyncClient) -> None:
    r = await cand.post(
        f"{ME}/experiences",
        json={
            "title": "Engineer",
            "company_name": "Acme",
            "start_date": "2018-01-01",
            "end_date": "2021-01-01",
        },
    )
    assert r.status_code == 201, r.text
    exp_id = r.json()["id"]
    await cand.post(
        f"{ME}/experiences",
        json={
            "title": "Senior Engineer",
            "company_name": "Globex",
            "start_date": "2021-01-01",
            "is_current": True,
            "end_date": "2022-01-01",
        },
    )
    exps = (await cand.get(f"{ME}/experiences")).json()
    assert exps[0]["title"] == "Senior Engineer" and exps[0]["end_date"] is None  # current first
    years = (await cand.get(f"{ME}/profile")).json()["total_years_experience"]
    assert years >= 8

    r = await cand.put(
        f"{ME}/experiences/{exp_id}",
        json={
            "title": "Engineer II",
            "company_name": "Acme",
            "start_date": "2018-01-01",
            "end_date": "2020-01-01",
        },
    )
    assert r.json()["title"] == "Engineer II"
    assert (await cand.delete(f"{ME}/experiences/{exp_id}")).status_code == 204
    assert len((await cand.get(f"{ME}/experiences")).json()) == 1


async def test_experience_date_validation(cand: httpx.AsyncClient) -> None:
    r = await cand.post(
        f"{ME}/experiences",
        json={
            "title": "X",
            "company_name": "Y",
            "start_date": "2022-01-01",
            "end_date": "2021-01-01",
        },
    )
    assert r.status_code == 422
    r = await cand.post(
        f"{ME}/experiences",
        json={"title": "X", "company_name": "Y", "start_date": "2999-01-01"},
    )
    assert r.status_code == 422


async def test_education_crud(cand: httpx.AsyncClient) -> None:
    r = await cand.post(
        f"{ME}/educations", json={"institution": "MIT", "degree": "BSc", "field_of_study": "CS"}
    )
    assert r.status_code == 201
    eid = r.json()["id"]
    r = await cand.put(f"{ME}/educations/{eid}", json={"institution": "MIT", "degree": "MSc"})
    assert r.json()["degree"] == "MSc"
    assert (await cand.delete(f"{ME}/educations/{eid}")).status_code == 204


# ------------------------------------------------------------------ skills


async def test_skill_autocomplete(cand: httpx.AsyncClient) -> None:
    names = [s["name"] for s in (await cand.get(f"{API}/skills", params={"q": "post"})).json()]
    assert names[0] == "PostgreSQL"
    names = [s["name"] for s in (await cand.get(f"{API}/skills", params={"q": "k8s"})).json()]
    assert names == ["Kubernetes"]


async def test_skills_are_normalised_and_deduplicated(cand: httpx.AsyncClient) -> None:
    r = await cand.put(
        f"{ME}/skills",
        json=[
            {"name": "postgres", "years": 4},
            {"name": "PostgreSQL", "years": 5},  # same skill: later wins
            {"name": "py", "proficiency": "expert"},
            {"name": "Quantum Basket Weaving"},  # unknown -> unverified skill
        ],
    )
    assert r.status_code == 200, r.text
    skills = {s["name"]: s for s in r.json()}
    assert set(skills) == {"PostgreSQL", "Python", "Quantum Basket Weaving"}
    assert skills["PostgreSQL"]["years"] == 5
    assert skills["Python"]["proficiency"] == "expert"
    assert skills["Quantum Basket Weaving"]["is_verified"] is False
    # Unverified skills never show up in autocomplete for other users.
    assert (await cand.get(f"{API}/skills", params={"q": "basket"})).json() == []
    # PUT replaces the full set.
    r = await cand.put(f"{ME}/skills", json=[{"name": "Go"}])
    assert [s["name"] for s in r.json()] == ["Go"]


# ------------------------------------------------------------------ preferences & privacy


async def test_preferences_roundtrip(cand: httpx.AsyncClient) -> None:
    assert (await cand.get(f"{ME}/preferences")).json()["work_modes"] == []
    body = {
        "desired_titles": ["Backend Engineer"],
        "work_modes": ["remote", "hybrid"],
        "preferred_locations": [{"city": "Berlin", "country": "de"}],
        "min_salary": 120000,
        "salary_currency": "EUR",
        "employment_types": ["full_time"],
        "industries_exclude": ["Gambling"],
        "dealbreakers": ["work_modes", "min_salary"],
    }
    r = await cand.put(f"{ME}/preferences", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["preferred_locations"] == [{"city": "Berlin", "country": "DE"}]
    assert out["dealbreakers"] == ["work_modes", "min_salary"]
    r = await cand.put(f"{ME}/preferences", json=body | {"dealbreakers": ["favourite_colour"]})
    assert r.status_code == 422


async def test_discoverable_requires_consent(cand: httpx.AsyncClient) -> None:
    body = {"visibility": "discoverable", "job_search_status": "active"}
    r = await cand.put(f"{ME}/privacy", json=body)
    assert r.status_code == 403 and r.json()["code"] == "consent_required"

    r = await cand.put(f"{ME}/privacy", json=body | {"discoverability_consent": True})
    assert r.status_code == 200 and r.json()["visibility"] == "discoverable"
    consents = {c["consent_type"]: c for c in (await cand.get(f"{ME}/consents")).json()}
    assert consents["discoverability"]["granted"] is True
    assert consents["terms"]["granted"] is True

    # Withdrawing consent makes the profile private again.
    r = await cand.post(
        f"{ME}/consents", json={"consent_type": "discoverability", "granted": False}
    )
    assert r.status_code == 200
    assert (await cand.get(f"{ME}/privacy")).json()["visibility"] == "private"


async def test_terms_consent_cannot_be_withdrawn_via_api(cand: httpx.AsyncClient) -> None:
    r = await cand.post(f"{ME}/consents", json={"consent_type": "terms", "granted": False})
    assert r.status_code == 422


async def test_block_company(cand: httpx.AsyncClient, actors: Actors) -> None:
    r = await cand.post(f"{ME}/blocked-companies", json={"company_slug": actors.company_a["slug"]})
    assert r.status_code == 200
    assert [b["slug"] for b in r.json()] == [actors.company_a["slug"]]
    # Idempotent.
    r = await cand.post(f"{ME}/blocked-companies", json={"company_slug": actors.company_a["slug"]})
    assert len(r.json()) == 1
    assert (
        await cand.post(f"{ME}/blocked-companies", json={"company_slug": "nope"})
    ).status_code == 404
    assert (
        await cand.delete(f"{ME}/blocked-companies/{actors.company_a['id']}")
    ).status_code == 204
    assert (await cand.get(f"{ME}/blocked-companies")).json() == []


# ------------------------------------------------------------------ resumes


async def test_resume_upload_primary_download_delete(cand: httpx.AsyncClient) -> None:
    r = await cand.post(f"{ME}/resumes", files={"file": ("my cv.pdf", PDF, "application/pdf")})
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["is_primary"] is True and first["mime_type"] == "application/pdf"
    assert first["original_filename"] == "my cv.pdf"

    r = await cand.post(
        f"{ME}/resumes", files={"file": ("cv", docx_bytes(), "application/octet-stream")}
    )
    second = r.json()
    assert second["is_primary"] is False and second["original_filename"] == "cv.docx"

    assert (await cand.post(f"{ME}/resumes/{second['id']}/primary")).status_code == 204
    listed = (await cand.get(f"{ME}/resumes")).json()
    assert [x["id"] for x in listed if x["is_primary"]] == [second["id"]]

    r = await cand.get(f"{ME}/resumes/{first['id']}/file")
    assert r.status_code == 200 and r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    assert "attachment" in r.headers["content-disposition"]

    assert (await cand.delete(f"{ME}/resumes/{second['id']}")).status_code == 204
    listed = (await cand.get(f"{ME}/resumes")).json()
    assert [x["id"] for x in listed] == [first["id"]] and listed[0]["is_primary"] is True
    assert (await cand.get(f"{ME}/resumes/{second['id']}/file")).status_code == 404


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [
        ("evil.pdf", b"MZ\x90\x00 not a pdf", 415),  # extension lies; content decides
        ("archive.docx", b"PK\x03\x04garbage", 415),
        ("empty.pdf", b"", 422),
        ("huge.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024), 413),
    ],
)
async def test_resume_upload_rejects_bad_files(
    cand: httpx.AsyncClient, name: str, data: bytes, status: int
) -> None:
    r = await cand.post(f"{ME}/resumes", files={"file": (name, data, "application/pdf")})
    assert r.status_code == status, r.text


async def test_filename_is_sanitised(cand: httpx.AsyncClient) -> None:
    r = await cand.post(
        f"{ME}/resumes", files={"file": ('../../etc/"pass"wd.pdf', PDF, "application/pdf")}
    )
    name = r.json()["original_filename"]
    assert "/" not in name and '"' not in name and name.endswith(".pdf")


# ------------------------------------------------------------------ isolation between candidates


async def test_candidates_cannot_touch_each_others_records(make_client: ClientFactory) -> None:
    alice, bob = await make_client(), await make_client()
    await register(alice, "candidate")
    await register(bob, "candidate")
    exp = (
        await alice.post(
            f"{ME}/experiences",
            json={"title": "A", "company_name": "B", "start_date": "2020-01-01"},
        )
    ).json()
    resume = (
        await alice.post(f"{ME}/resumes", files={"file": ("a.pdf", PDF, "application/pdf")})
    ).json()

    body = {"title": "hacked", "company_name": "x", "start_date": "2020-01-01"}
    assert (await bob.put(f"{ME}/experiences/{exp['id']}", json=body)).status_code == 404
    assert (await bob.delete(f"{ME}/experiences/{exp['id']}")).status_code == 404
    assert (await bob.get(f"{ME}/resumes/{resume['id']}/file")).status_code == 404
    assert (await bob.delete(f"{ME}/resumes/{resume['id']}")).status_code == 404
    assert (await bob.get(f"{ME}/experiences")).json() == []
    assert (await alice.get(f"{ME}/experiences")).json()[0]["title"] == "A"


# ------------------------------------------------------------------ export & deletion


async def test_export_and_delete_account(
    cand: httpx.AsyncClient, make_client: ClientFactory
) -> None:
    await cand.post(
        f"{ME}/experiences", json={"title": "A", "company_name": "B", "start_date": "2020-01-01"}
    )
    r = await cand.get(f"{ME}/export")
    assert r.status_code == 200
    data = r.json()
    assert data["experiences"][0]["title"] == "A" and data["account"]["email"]

    assert (await cand.post(f"{ME}/delete", json={"password": "wrong"})).status_code == 403
    email = data["account"]["email"]
    assert (await cand.post(f"{ME}/delete", json={"password": PASSWORD})).status_code == 204
    other = await make_client()
    r = await other.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 401


# ------------------------------------------------------------------ access matrix


def _candidate_routes(app: FastAPI) -> list[tuple[str, str]]:
    out = []
    for path, ops in app.openapi()["paths"].items():
        if path.startswith(f"{API}/candidates/me"):
            out += [(m.upper(), path) for m in ops]
    return sorted(out)


def _fill(path: str) -> str:
    import re

    return re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


async def test_candidate_routes_reject_anonymous_and_company_accounts(
    app: FastAPI, actors: Actors
) -> None:
    routes = _candidate_routes(app)
    assert len(routes) >= 25
    failures: list[Any] = []
    for method, path in routes:
        url = _fill(path)
        anon = await actors.anon.request(method, url, json={})
        recruiter = await actors.recruiter_a.request(method, url, json={})
        if anon.status_code != 401 or recruiter.status_code != 403:
            failures.append((method, path, anon.status_code, recruiter.status_code))
    assert failures == []
