"""Celery worker entry point: `celery -A app.workers.celery_app worker`.

A single generic task runs any registered handler by name, so handlers stay plain async
functions shared with the inline and eager backends.
"""

import asyncio
import os

# Each task runs in its own event loop; pooled asyncpg connections cannot cross loops.
os.environ.setdefault("CP_DB_NULL_POOL", "1")

from celery import Celery

from app.core.config import settings

celery_app = Celery("careerpilot", broker=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="default",
    broker_connection_retry_on_startup=True,
)


@celery_app.task(name="careerpilot.run", bind=True, max_retries=3, default_retry_delay=10)
def run(self, name: str, **kwargs: object) -> None:  # type: ignore[no-untyped-def]
    from app.core.tasks import run_task

    try:
        asyncio.run(run_task(name, **kwargs))
    except Exception as e:  # retried with backoff, then dropped (and logged)
        raise self.retry(exc=e) from e


import app.ai.tasks  # noqa: E402 - registers handlers
import app.modules.matching.embedding  # noqa: E402,F401 - registers handlers
