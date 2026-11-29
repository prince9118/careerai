"""Test harness: a fresh database migrated to head, the API running as the non-owner
app role (so RLS is enforced exactly as in production), in-memory email and rate limits.
"""

import os
import re

PG_HOST = os.environ.get("TEST_PG_HOST", "localhost:5432")
TEST_DB = "careerpilot_test"
OWNER_DSN = f"postgresql://postgres:postgres@{PG_HOST}"

os.environ.update(
    {
        "CP_ENV": "test",
        "CP_DATABASE_URL": f"postgresql+asyncpg://careerpilot_app:app_password@{PG_HOST}/{TEST_DB}",
        "CP_MIGRATION_DATABASE_URL": f"postgresql+psycopg://postgres:postgres@{PG_HOST}/{TEST_DB}",
        "CP_RATE_LIMIT_BACKEND": "memory",
        "CP_EMAIL_BACKEND": "memory",
        "CP_TASK_BACKEND": "eager",
    }
)

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402
import psycopg  # noqa: E402
import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.email import MemoryEmailSender  # noqa: E402
from app.core.rate_limit import MemoryRateLimiter, NoopRateLimiter  # noqa: E402
from app.main import create_app  # noqa: E402

PASSWORD = "correct-horse-battery"
API = "/api/v1"


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    with psycopg.connect(f"{OWNER_DSN}/postgres", autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'careerpilot_app'").fetchone()
        if not exists:
            conn.execute("CREATE ROLE careerpilot_app LOGIN PASSWORD 'app_password' NOBYPASSRLS")
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.upgrade(cfg, "head")
    _seed_skills()
    yield


def _seed_skills() -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.modules.skills.service import seed_skills

    engine = create_engine(f"postgresql+psycopg://postgres:postgres@{PG_HOST}/{TEST_DB}")
    with Session(engine) as db:
        seed_skills(db)
    engine.dispose()


def _truncate() -> None:
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}", autocommit=True) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename NOT IN ('alembic_version', 'skills')"
            ).fetchall()
        ]
        if tables:
            conn.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE")
        conn.execute("DELETE FROM skills WHERE NOT is_verified")


@pytest.fixture(scope="session")
def app() -> FastAPI:
    application = create_app(settings)
    # Most tests create many accounts from one IP; tests that exercise rate limiting
    # opt in through the ``limiter`` fixture.
    application.state.rate_limiter = NoopRateLimiter()
    return application


@pytest.fixture(autouse=True)
def _all_ai_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests exercise every provider path (with FakeLLM); test_ai_tasks.py covers the
    production allowlist."""
    monkeypatch.setattr(settings, "ai_allowed_tasks", "*")


@pytest.fixture(autouse=True)
def _clean(app: FastAPI) -> Iterator[None]:
    yield
    _truncate()
    app.state.email.outbox.clear()


@pytest.fixture
def outbox(app: FastAPI) -> list[Any]:
    sender: MemoryEmailSender = app.state.email
    return sender.outbox


@pytest.fixture
def limiter(app: FastAPI) -> Iterator[MemoryRateLimiter]:
    previous = app.state.rate_limiter
    app.state.rate_limiter = MemoryRateLimiter()
    yield app.state.rate_limiter
    app.state.rate_limiter = previous


async def _add_csrf(request: httpx.Request) -> None:
    # Mirrors the frontend: echo the cp_csrf cookie in the X-CSRF-Token header.
    cookie_header = request.headers.get("cookie", "")
    m = re.search(r"(?:^|;\s*)cp_csrf=([^;]+)", cookie_header)
    if m and "x-csrf-token" not in request.headers:
        request.headers["X-CSRF-Token"] = m.group(1)


ClientFactory = Callable[..., Awaitable[httpx.AsyncClient]]


@pytest.fixture
async def make_client(app: FastAPI) -> AsyncIterator[ClientFactory]:
    clients: list[httpx.AsyncClient] = []

    async def _make(csrf: bool = True) -> httpx.AsyncClient:
        c = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            event_hooks={"request": [_add_csrf] if csrf else []},
        )
        clients.append(c)
        return c

    yield _make
    for c in clients:
        await c.aclose()


@pytest.fixture
async def client(make_client: ClientFactory) -> httpx.AsyncClient:
    return await make_client()


# ------------------------------------------------------------------ actor helpers

_counter = {"n": 0}


def unique_email(prefix: str = "user") -> str:
    _counter["n"] += 1
    return f"{prefix}{_counter['n']}@example.com"


async def register(
    client: httpx.AsyncClient,
    account_type: str = "candidate",
    email: str | None = None,
    password: str = PASSWORD,
    full_name: str = "Test User",
) -> dict[str, Any]:
    r = await client.post(
        f"{API}/auth/register",
        json={
            "email": email or unique_email(account_type),
            "password": password,
            "full_name": full_name,
            "account_type": account_type,
            "accept_terms_version": settings.terms_version,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def create_company(client: httpx.AsyncClient, name: str = "Acme Corp") -> dict[str, Any]:
    r = await client.post(f"{API}/companies", json={"name": name, "industry": "Software"})
    assert r.status_code == 201, r.text
    return r.json()


def last_token(outbox: list[Any], path: str) -> str:
    for email in reversed(outbox):
        m = re.search(rf"{re.escape(path)}([A-Za-z0-9_\-]+)", email.text)
        if m:
            return m.group(1)
    raise AssertionError(f"no email containing {path}")


async def invite_and_join(
    admin: httpx.AsyncClient,
    member: httpx.AsyncClient,
    outbox: list[Any],
    role: str = "recruiter",
) -> dict[str, Any]:
    me = await register(member, "company_member")
    r = await admin.post(f"{API}/company/invitations", json={"email": me["email"], "role": role})
    assert r.status_code == 201, r.text
    token = last_token(outbox, "/invite/")
    r = await member.post(f"{API}/invitations/{token}/accept")
    assert r.status_code == 200, r.text
    return r.json()


class Actors:
    """Two companies (A, B) each with an admin and a recruiter, plus a candidate."""

    def __init__(self) -> None:
        self.anon: httpx.AsyncClient
        self.candidate: httpx.AsyncClient
        self.orphan: httpx.AsyncClient  # company account with no company
        self.admin_a: httpx.AsyncClient
        self.recruiter_a: httpx.AsyncClient
        self.admin_b: httpx.AsyncClient
        self.recruiter_b: httpx.AsyncClient
        self.company_a: dict[str, Any]
        self.company_b: dict[str, Any]
        self.recruiter_a_me: dict[str, Any]
        self.recruiter_b_me: dict[str, Any]


@pytest.fixture
async def actors(make_client: ClientFactory, outbox: list[Any]) -> Actors:
    a = Actors()
    a.anon = await make_client()
    a.candidate = await make_client()
    await register(a.candidate, "candidate")
    a.orphan = await make_client()
    await register(a.orphan, "company_member")

    a.admin_a, a.recruiter_a = await make_client(), await make_client()
    await register(a.admin_a, "company_member", full_name="Alice Admin")
    a.company_a = await create_company(a.admin_a, "Company A")
    a.recruiter_a_me = await invite_and_join(a.admin_a, a.recruiter_a, outbox)

    a.admin_b, a.recruiter_b = await make_client(), await make_client()
    await register(a.admin_b, "company_member", full_name="Bob Admin")
    a.company_b = await create_company(a.admin_b, "Company B")
    a.recruiter_b_me = await invite_and_join(a.admin_b, a.recruiter_b, outbox)
    return a


JOB_DESCRIPTION = (
    "We are hiring a backend engineer to design and build reliable APIs, data pipelines and "
    "services that power our product."
)


async def make_job(
    client: httpx.AsyncClient,
    title: str = "Backend Engineer",
    skills: list[dict[str, Any]] | None = None,
    publish: bool = False,
    **fields: Any,
) -> dict[str, Any]:
    body = {"title": title, "description_md": JOB_DESCRIPTION, "work_mode": "remote"} | fields
    r = await client.post(f"{API}/company/jobs", json=body)
    assert r.status_code == 201, r.text
    job = r.json()
    r = await client.put(
        f"{API}/company/jobs/{job['id']}/requirements",
        json={
            "skills": skills
            or [{"name": "Python"}, {"name": "PostgreSQL", "importance": "preferred"}]
        },
    )
    assert r.status_code == 200, r.text
    job = r.json()
    if publish:
        r = await client.post(f"{API}/company/jobs/{job['id']}/publish")
        assert r.status_code == 200, r.text
        job = r.json()
    return job


async def make_application(company_admin: httpx.AsyncClient, tenant: str) -> tuple[str, str]:
    """A published job in the admin's company, one applicant and one interview.
    Returns (application_id, interview_id)."""
    from datetime import UTC, datetime, timedelta

    job = await make_job(company_admin, title=f"Matrix {tenant}", publish=True)
    c = httpx.AsyncClient(
        transport=company_admin._transport,
        base_url="http://test",
        event_hooks={"request": [_add_csrf]},
    )
    try:
        await register(c, "candidate")
        r = await c.post(f"{API}/applications", json={"job_id": job["id"]})
        assert r.status_code == 201, r.text
        app_id = r.json()["id"]
    finally:
        await c.aclose()
    when = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    r = await company_admin.post(
        f"{API}/company/applications/{app_id}/interviews",
        json={"kind": "screen", "scheduled_at": when},
    )
    assert r.status_code == 201, r.text
    return app_id, r.json()["id"]
