"""Background task dispatch.

Handlers are registered by name and receive only ids (never ORM objects), so the same
handler runs in any backend:

- ``inline``: asyncio task in the API process (hosts without background workers, such as
  Render's free plan).
- ``celery``: sent to Celery workers through Redis (docker compose, paid hosts).
- ``eager``: awaited immediately (tests: deterministic, no sleeps).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

log = logging.getLogger(__name__)

Handler = Callable[..., Awaitable[None]]
HANDLERS: dict[str, Handler] = {}


def task(name: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        HANDLERS[name] = fn
        return fn

    return register


async def run_task(name: str, **kwargs: Any) -> None:
    handler = HANDLERS.get(name)
    if handler is None:
        log.warning("no handler registered for task %s", name)
        return
    try:
        await handler(**kwargs)
    except Exception:
        log.exception("task %s failed", name, extra={"task_kwargs": kwargs})
        raise


class TaskQueue(Protocol):
    async def enqueue(self, name: str, **kwargs: Any) -> None: ...


class EagerTaskQueue:
    async def enqueue(self, name: str, **kwargs: Any) -> None:
        await run_task(name, **kwargs)


class InlineTaskQueue:
    def __init__(self) -> None:
        self._running: set[asyncio.Task[None]] = set()

    async def enqueue(self, name: str, **kwargs: Any) -> None:
        t = asyncio.create_task(self._safe(name, kwargs))
        self._running.add(t)  # keep a reference so the task is not garbage-collected
        t.add_done_callback(self._running.discard)

    @staticmethod
    async def _safe(name: str, kwargs: dict[str, Any]) -> None:
        try:
            await run_task(name, **kwargs)
        except Exception:  # noqa: S110 - already logged in run_task; nothing awaits it
            pass


class CeleryTaskQueue:
    async def enqueue(self, name: str, **kwargs: Any) -> None:
        from app.workers.celery_app import celery_app

        await asyncio.to_thread(
            celery_app.send_task, "careerpilot.run", args=[name], kwargs=_jsonable(kwargs)
        )


def _jsonable(kwargs: dict[str, Any]) -> dict[str, Any]:
    return {
        k: str(v) if not isinstance(v, (int, float, str, bool, type(None))) else v
        for k, v in kwargs.items()
    }
