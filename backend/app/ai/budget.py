"""Hard spending cap for the model provider.

Every OpenAI request goes through ``OpenAIClient._post``, which calls ``ensure()`` first and
``charge()`` after a successful response. Spend is kept in Postgres (``ai_spend``), reachable
only through two SECURITY DEFINER functions, so it survives restarts and is shared by the API,
the worker and the eval. When the next request could take spend past the limit, it is refused
with ``BudgetExceeded`` (an ``LLMError``), and every feature falls back to its offline version.
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Numeric, cast, func, select

from app.core.config import settings

log = logging.getLogger(__name__)

# USD per 1M tokens (input, output). Used for the cap and for cost reporting.
PRICING: dict[str, tuple[float, float]] = {
    "gpt-5-nano": (0.05, 0.40),
    "gpt-5-mini": (0.25, 2.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4o-mini": (0.15, 0.60),
    "text-embedding-3-small": (0.02, 0.0),
    "text-embedding-3-large": (0.13, 0.0),
}
# Models without a known price are charged pessimistically, so the cap still holds.
UNKNOWN_PRICE = (5.00, 20.00)
# Structured outputs carry no explicit token limit; assume this many output tokens up front.
DEFAULT_OUTPUT_ESTIMATE = 2_000


class BudgetExceeded(Exception):
    """Raised (wrapped as LLMError by the gateway) when the cap would be exceeded."""


def price(model: str | None) -> tuple[float, float]:
    if model in PRICING:
        return PRICING[model]  # type: ignore[index]
    base = next((p for name, p in PRICING.items() if model and model.startswith(name)), None)
    if base is not None:  # dated snapshots, e.g. gpt-5-nano-2025-08-07
        return base
    log.warning("no price for model %s; charging the pessimistic default", model)
    return UNKNOWN_PRICE


def cost(model: str | None, input_tokens: int, output_tokens: int) -> float:
    inp, out = price(model)
    return (input_tokens * inp + output_tokens * out) / 1_000_000


def estimate(body: dict[str, Any]) -> float:
    """Worst-case cost of a request before sending it: ~4 characters per input token, plus
    the full output allowance."""
    payload = body.get("messages", body.get("input", ""))
    input_tokens = len(json.dumps(payload, default=str)) // 4 + 1
    output_tokens = 0
    if "messages" in body:
        output_tokens = int(body.get("max_completion_tokens") or DEFAULT_OUTPUT_ESTIMATE)
    return cost(body.get("model"), input_tokens, output_tokens)


def period_key(now: datetime | None = None) -> str:
    if settings.ai_budget_period == "total":
        return "total"
    return (now or datetime.now(UTC)).strftime("%Y-%m")


async def spent() -> float:
    from app.core.db import SessionLocal

    async with SessionLocal() as db:
        return float(await db.scalar(select(func.cp_ai_spend(period_key()))) or 0)


async def ensure(expected_cost: float) -> None:
    limit = settings.ai_budget_usd
    if limit <= 0:
        raise BudgetExceeded("AI budget is set to $0")
    used = await spent()
    if used + expected_cost > limit:
        raise BudgetExceeded(f"AI budget reached (${used:.2f} of ${limit:.2f})")


async def charge(usd: float) -> float:
    """Add actual spend; returns the new total for the period."""
    from app.core.db import SessionLocal

    if usd <= 0:
        return await spent()
    async with SessionLocal() as db:
        total = await db.scalar(
            select(func.cp_ai_add_spend(period_key(), cast(round(usd, 6), Numeric(12, 6))))
        )
        await db.commit()
    return float(total or 0)
