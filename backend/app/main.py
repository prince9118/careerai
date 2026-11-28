import logging
import re
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from sqlalchemy import text

from app.ai import tasks as _ai_tasks  # noqa: F401 - registers background task handlers
from app.core.config import Settings, settings
from app.core.db import engine
from app.core.email import (
    ConsoleEmailSender,
    EmailSender,
    MemoryEmailSender,
    ResendEmailSender,
    SMTPEmailSender,
)
from app.core.errors import install_error_handlers
from app.core.rate_limit import MemoryRateLimiter, NoopRateLimiter, RateLimiter, RedisRateLimiter
from app.core.tasks import CeleryTaskQueue, EagerTaskQueue, InlineTaskQueue, TaskQueue
from app.modules.aitools.router import router as aitools_router
from app.modules.applications.router import router as applications_router
from app.modules.assistant.router import router as assistant_router
from app.modules.audit.router import router as audit_router
from app.modules.candidates.router import router as candidates_router
from app.modules.companies.router import router as companies_router
from app.modules.identity.router import router as identity_router
from app.modules.jobs.router import router as jobs_router
from app.modules.matching import embedding as _embedding_tasks  # noqa: F401
from app.modules.matching.router import router as matching_router

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _build_email(cfg: Settings) -> EmailSender:
    if cfg.email_backend == "smtp":
        return SMTPEmailSender(cfg.smtp_host, cfg.smtp_port, cfg.email_from)
    if cfg.email_backend == "resend":
        assert cfg.resend_api_key is not None
        return ResendEmailSender(cfg.resend_api_key.get_secret_value(), cfg.email_from)
    if cfg.email_backend == "memory":
        return MemoryEmailSender()
    return ConsoleEmailSender()


def _build_rate_limiter(cfg: Settings) -> RateLimiter:
    if cfg.rate_limit_backend == "redis":
        return RedisRateLimiter(cfg.redis_url)
    if cfg.rate_limit_backend == "memory":
        return MemoryRateLimiter()
    return NoopRateLimiter()


def _build_tasks(cfg: Settings) -> TaskQueue:
    if cfg.task_backend == "celery":
        return CeleryTaskQueue()
    if cfg.task_backend == "eager":
        return EagerTaskQueue()
    return InlineTaskQueue()


def create_app(cfg: Settings = settings) -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    app = FastAPI(
        title="CareerPilot API",
        version="0.1.0",
        openapi_url=f"{cfg.api_prefix}/openapi.json",
        docs_url=f"{cfg.api_prefix}/docs",
        redoc_url=None,
    )
    app.state.email = _build_email(cfg)
    app.state.rate_limiter = _build_rate_limiter(cfg)
    app.state.tasks = _build_tasks(cfg)
    install_error_handlers(app)

    @app.middleware("http")
    async def request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if cfg.api_prefix in request.url.path and not request.url.path.endswith("/docs"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    for r in (
        identity_router,
        companies_router,
        audit_router,
        candidates_router,
        jobs_router,
        matching_router,
        applications_router,
        assistant_router,
        aitools_router,
    ):
        app.include_router(r, prefix=cfg.api_prefix)

    @app.get(f"{cfg.api_prefix}/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(f"{cfg.api_prefix}/ready", tags=["health"])
    async def ready() -> dict[str, str]:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ready"}

    return app


app = create_app()
