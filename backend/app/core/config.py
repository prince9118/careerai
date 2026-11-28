from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-insecure-secret-change-me-0123456789"  # noqa: S105 - dev placeholder; rejected in prod


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CP_", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    api_prefix: str = "/api/v1"

    # The API connects as a non-owner login role (member of cp_app) so RLS applies.
    database_url: str = (
        "postgresql+asyncpg://careerpilot_app:app_password@localhost:5432/careerpilot"
    )
    # Migrations run as the schema owner.
    migration_database_url: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/careerpilot"
    )
    db_app_login_role: str = "careerpilot_app"

    redis_url: str = "redis://localhost:6379/0"
    rate_limit_backend: Literal["redis", "memory", "disabled"] = "redis"

    jwt_secret: SecretStr = SecretStr(_DEV_SECRET)
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_days: int = 30
    refresh_reuse_grace_seconds: int = 20
    cookie_secure: bool = False
    cookie_domain: str | None = None

    frontend_url: str = "http://localhost:3000"

    email_backend: Literal["smtp", "console", "memory"] = "smtp"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    email_from: str = "CareerPilot <no-reply@careerpilot.local>"

    invitation_ttl_days: int = 7
    email_token_ttl_hours: int = 24
    terms_version: str = "2026-11-01"
    privacy_version: str = "2026-11-01"

    @model_validator(mode="after")
    def _check_prod(self) -> "Settings":
        if self.env == "prod":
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
