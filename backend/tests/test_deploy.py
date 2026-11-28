"""Deployment plumbing: settings derivation, Resend email, DB role bootstrap."""

import json

import httpx
import psycopg
import pytest

from app.cli import bootstrap_db
from app.core.config import Settings, get_settings
from app.core.email import Email, ResendEmailSender
from tests.conftest import OWNER_DSN, TEST_DB


def test_database_urls_derived_from_owner_url() -> None:
    cfg = Settings(
        db_owner_url="postgresql://owner:s3cret@db.internal:5432/careerpilot",
        db_app_password="p/w+d=",  # base64-style generated secrets need URL-escaping
    )
    assert (
        cfg.migration_database_url
        == "postgresql+psycopg://owner:s3cret@db.internal:5432/careerpilot"
    )
    assert cfg.database_url == (
        "postgresql+asyncpg://careerpilot_app:p%2Fw%2Bd%3D@db.internal:5432/careerpilot"
    )


def test_owner_url_without_port_and_postgres_scheme() -> None:
    cfg = Settings(db_owner_url="postgres://o:p@host/db", db_app_password="x")
    assert cfg.database_url == "postgresql+asyncpg://careerpilot_app:x@host/db"


def test_owner_url_requires_app_password() -> None:
    with pytest.raises(ValueError, match="CP_DB_APP_PASSWORD"):
        Settings(db_owner_url="postgresql://o:p@host/db")


def test_prod_requires_resend_key_and_secure_cookies() -> None:
    secret = "x" * 40
    with pytest.raises(ValueError, match="CP_RESEND_API_KEY"):
        Settings(env="prod", jwt_secret=secret, cookie_secure=True, email_backend="resend")
    with pytest.raises(ValueError, match="CP_COOKIE_SECURE"):
        Settings(env="prod", jwt_secret=secret, cookie_secure=False, email_backend="console")
    with pytest.raises(ValueError, match="CP_JWT_SECRET"):
        Settings(env="prod", cookie_secure=True, email_backend="console")


async def test_resend_sender_posts_expected_payload() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "email_123"})

    sender = ResendEmailSender(
        "re_test", "CareerPilot <hi@example.com>", httpx.MockTransport(handler)
    )
    await sender.send(Email(to="a@example.com", subject="Hello", text="Body"))

    (req,) = seen
    assert str(req.url) == "https://api.resend.com/emails"
    assert req.headers["authorization"] == "Bearer re_test"
    assert json.loads(req.content) == {
        "from": "CareerPilot <hi@example.com>",
        "to": ["a@example.com"],
        "subject": "Hello",
        "text": "Body",
    }


async def test_resend_failure_does_not_raise() -> None:
    sender = ResendEmailSender(
        "re_test", "x@example.com", httpx.MockTransport(lambda r: httpx.Response(500))
    )
    await sender.send(Email(to="a@example.com", subject="s", text="t"))  # logged, not raised


@pytest.fixture
def bootstrap_settings(monkeypatch: pytest.MonkeyPatch):
    cfg = get_settings()
    monkeypatch.setattr(
        cfg,
        "migration_database_url",
        f"postgresql+psycopg://postgres:postgres@{OWNER_DSN.split('@')[1]}/{TEST_DB}",
    )
    return cfg


def test_bootstrap_creates_missing_role(
    bootstrap_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pydantic import SecretStr

    role = "cp_bootstrap_probe"
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}", autocommit=True) as conn:
        conn.execute(f"DROP ROLE IF EXISTS {role}")
    monkeypatch.setattr(bootstrap_settings, "db_app_login_role", role)
    monkeypatch.setattr(bootstrap_settings, "db_app_password", SecretStr("probe-pass"))
    try:
        assert bootstrap_db() == 0
        with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}") as conn:
            row = conn.execute(
                "SELECT rolcanlogin, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s",
                (role,),
            ).fetchone()
        assert row == (True, False, False)
        assert bootstrap_db() == 0  # idempotent
    finally:
        with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}", autocommit=True) as conn:
            conn.execute(f"DROP ROLE IF EXISTS {role}")


def test_bootstrap_without_password_fails_for_missing_role(
    bootstrap_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bootstrap_settings, "db_app_login_role", "cp_never_created")
    monkeypatch.setattr(bootstrap_settings, "db_app_password", None)
    assert bootstrap_db() == 1


def test_blank_secrets_are_treated_as_unset() -> None:
    cfg = Settings(openai_api_key="", resend_api_key="  ")
    assert cfg.openai_api_key is None and cfg.resend_api_key is None
