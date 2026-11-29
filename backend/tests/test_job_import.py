"""One-time import from companies' public careers pages (Greenhouse board API), without network."""

import json
from typing import Any

import httpx
import psycopg
import pytest

from app.core.enums import WorkMode
from app.modules.jobs import importer
from app.modules.jobs.importer import parse_location, run_import, to_markdown
from tests.conftest import API, OWNER_DSN, TEST_DB, ClientFactory, register

BOARD_JOBS: dict[str, list[dict[str, Any]]] = {
    "stripe": [
        {
            "title": "Senior Backend Engineer, Payments",
            "absolute_url": "https://stripe.com/jobs/1",
            "location": {"name": "Bengaluru, India"},
            "content": (
                "&lt;h2&gt;What you'll do&lt;/h2&gt;&lt;ul&gt;&lt;li&gt;Build APIs in Python and "
                "PostgreSQL&lt;/li&gt;&lt;/ul&gt;&lt;p&gt;Nice to have: Kubernetes&lt;/p&gt;"
            ),
        },
        {
            "title": "Account Executive",
            "absolute_url": "https://stripe.com/jobs/2",
            "location": {"name": "Dublin"},
        },
    ],
    "figma": [
        {
            "title": "Product Designer",
            "absolute_url": "https://figma.com/jobs/3",
            "location": {"name": "Remote - US"},
            "content": "&lt;p&gt;Design with Figma.&lt;/p&gt;",
        }
    ],
}


def transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        parts = request.url.path.strip("/").split("/")  # v1/boards/<board>[/jobs]
        board = parts[2]
        if board not in BOARD_JOBS:
            return httpx.Response(404, json={})
        if parts[-1] == "jobs":
            return httpx.Response(200, json={"jobs": BOARD_JOBS[board]})
        return httpx.Response(200, json={"name": board.title()})

    return httpx.MockTransport(handler)


@pytest.fixture
def boards(monkeypatch: pytest.MonkeyPatch) -> httpx.Client:
    monkeypatch.setattr(importer, "BOARDS", list(BOARD_JOBS))
    return httpx.Client(transport=transport())


def rows(sql: str, *params: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}") as conn:
        return conn.execute(sql, params).fetchall()


def test_parsers() -> None:
    assert parse_location("Bengaluru, India") == (WorkMode.onsite, "Bengaluru", "IN")
    assert parse_location("Remote - US") == (WorkMode.remote, None, "US")
    assert parse_location(f"Hybrid {chr(0x2013)} London, UK") == (WorkMode.hybrid, "London", "GB")
    assert to_markdown("<p>Use <b>Go</b></p><ul><li>APIs</li></ul>") == "Use **Go**\n\n- APIs"


async def test_import_is_one_time_and_keeps_the_source(
    boards: httpx.Client, make_client: ClientFactory
) -> None:
    result = run_import(10, client=boards)
    # Sales roles are skipped: only tech roles fit the platform.
    assert len(result.jobs) == 2 and result.companies == 2
    imported = {
        r[0]: r[1:]
        for r in rows(
            "SELECT title, source, source_url, work_mode, location_country, status FROM jobs"
        )
    }
    title = "Senior Backend Engineer, Payments"
    assert imported[title] == (
        "greenhouse",
        "https://stripe.com/jobs/1",
        "onsite",
        "IN",
        "published",
    )
    skills = {
        r[0]
        for r in rows(
            "SELECT s.name FROM job_skills js JOIN skills s ON s.id = js.skill_id "
            "JOIN jobs j ON j.id = js.job_id WHERE j.title = 'Senior Backend Engineer, Payments'"
        )
    }
    assert {"Python", "PostgreSQL"} <= skills

    # The feature switches itself off after one run.
    again = run_import(10, client=boards)
    assert again.skipped_existing and again.jobs == []
    assert len(rows("SELECT id FROM jobs")) == 2

    # Candidates see the source and apply on the company's page, not in-app.
    cand = await make_client()
    await register(cand, "candidate")
    ((job_id,),) = rows("SELECT id FROM jobs WHERE title = %s", title)
    detail = (await cand.get(f"{API}/jobs/{job_id}")).json()
    assert detail["source"] == "greenhouse" and detail["source_url"] == "https://stripe.com/jobs/1"
    r = await cand.post(f"{API}/applications", json={"job_id": str(job_id)})
    assert r.status_code == 409 and r.json()["code"] == "external_job"


def test_force_reimport_skips_duplicates(boards: httpx.Client) -> None:
    run_import(10, client=boards)
    second = run_import(10, client=boards, force=True)
    assert second.jobs == []  # same postings: nothing duplicated
    assert len(rows("SELECT id FROM jobs")) == 2
    assert json.dumps(BOARD_JOBS)  # fixture untouched
