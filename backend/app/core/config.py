from functools import lru_cache
from typing import Literal
from urllib.parse import quote, urlsplit, urlunsplit

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-insecure-secret-change-me-0123456789"  # noqa: S105 - dev placeholder; rejected in prod


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CP_", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    api_prefix: str = "/api/v1"

    # The API connects as a non-owner login role so RLS policies apply to it.
    database_url: str = (
        "postgresql+asyncpg://careerpilot_app:app_password@localhost:5432/careerpilot"
    )
    # Migrations run as the schema owner.
    migration_database_url: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/careerpilot"
    )
    db_app_login_role: str = "careerpilot_app"
    # Hosting platforms (e.g. Render) hand out a single owner connection string. When set,
    # both URLs above are derived from it: migrations use the owner, the API uses the
    # login role with CP_DB_APP_PASSWORD.
    db_owner_url: SecretStr | None = None
    db_app_password: SecretStr | None = None

    redis_url: str = "redis://localhost:6379/0"
    task_backend: Literal["inline", "celery", "eager"] = "inline"
    rate_limit_backend: Literal["redis", "memory", "disabled"] = "redis"
    # Multiplies every limit. 1 in production; raised for local/E2E stacks where many test
    # accounts register from one IP.
    rate_limit_scale: float = 1.0

    jwt_secret: SecretStr = SecretStr(_DEV_SECRET)
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_days: int = 30
    refresh_reuse_grace_seconds: int = 20
    cookie_secure: bool = False
    cookie_domain: str | None = None

    frontend_url: str = "http://localhost:3000"

    email_backend: Literal["smtp", "resend", "console", "memory"] = "smtp"
    resend_api_key: SecretStr | None = None
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    email_from: str = "CareerPilot <no-reply@careerpilot.local>"

    # AI. Without an API key every AI service uses its deterministic offline implementation.
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    # Cheapest capable models by default: gpt-5-nano for text, text-embedding-3-small for
    # vectors. Reasoning effort "minimal" keeps hidden reasoning tokens (billed as output) low.
    openai_chat_model: str = "gpt-5-nano"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_reasoning_effort: str | None = "minimal"
    llm_timeout_seconds: float = 60.0
    # Hard cap on provider spend. 0 disables provider calls entirely (everything offline).
    ai_budget_usd: float = 10.0
    ai_budget_period: Literal["month", "total"] = "month"
    # Which AI tasks may use the provider. Everything else runs its offline version.
    # Default: only where a model clearly earns its cost (reading a resume, reading or
    # drafting a job description). "*" allows every task.
    ai_allowed_tasks: str = "resume_parse,jd_extract,jd_generate"

    def ai_task_allowed(self, task: str) -> bool:
        allowed = {t.strip() for t in self.ai_allowed_tasks.split(",") if t.strip()}
        return "*" in allowed or task in allowed

    # Celery workers run each task in a fresh event loop, so they must not pool connections.
    db_null_pool: bool = False

    invitation_ttl_days: int = 7
    email_token_ttl_hours: int = 24
    terms_version: str = "2026-11-01"
    privacy_version: str = "2026-11-01"

    @field_validator(
        "openai_api_key", "resend_api_key", "db_owner_url", "db_app_password", mode="before"
    )
    @classmethod
    def _blank_is_unset(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def _derive_database_urls(self) -> "Settings":
        if self.db_owner_url is None:
            return self
        if self.db_app_password is None:
            raise ValueError("CP_DB_APP_PASSWORD is required when CP_DB_OWNER_URL is set")
        parts = urlsplit(self.db_owner_url.get_secret_value())
        host = parts.hostname or "localhost"
        netloc_host = f"{host}:{parts.port}" if parts.port else host
        self.migration_database_url = urlunsplit(parts._replace(scheme="postgresql+psycopg"))
        app_netloc = (
            f"{quote(self.db_app_login_role, safe='')}:"
            f"{quote(self.db_app_password.get_secret_value(), safe='')}@{netloc_host}"
        )
        self.database_url = urlunsplit(
            parts._replace(scheme="postgresql+asyncpg", netloc=app_netloc)
        )
        return self

    @model_validator(mode="after")
    def _check_prod(self) -> "Settings":
        if self.env == "prod":
            if self.email_backend == "resend" and self.resend_api_key is None:
                raise ValueError("CP_RESEND_API_KEY is required for the resend email backend")
            secret = self.jwt_secret.get_secret_value()
            if secret == _DEV_SECRET or len(secret) < 32:
                raise ValueError("CP_JWT_SECRET must be set to a random value of >= 32 chars")
            if not self.cookie_secure:
                raise ValueError("CP_COOKIE_SECURE must be true in prod")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
