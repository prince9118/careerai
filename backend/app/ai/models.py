import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UUIDPk


class AIRun(UUIDPk, Base):
    """One row per AI call (LLM or offline fallback): the audit trail for evaluation,
    cost tracking and debugging. Inputs are stored as a hash, never verbatim."""

    __tablename__ = "ai_runs"
    __table_args__ = (Index("ix_ai_runs_task_created", "task", "created_at"),)

    task: Mapped[str] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(20))  # openai | offline | fake
    model: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    subject_type: Mapped[str | None] = mapped_column(String(40))
    subject_id: Mapped[str | None] = mapped_column(String(64))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE")
    )
    input_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))  # ok | invalid_output | error
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(10, 6), default=0)
    error: Mapped[str | None] = mapped_column(String(500))
    meta: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AISpend(Base):
    """Running provider spend per period ('YYYY-MM' or 'total'). Only reachable through
    cp_ai_spend / cp_ai_add_spend (SECURITY DEFINER); see app/ai/budget.py."""

    __tablename__ = "ai_spend"

    period: Mapped[str] = mapped_column(String(16), primary_key=True)
    usd: Mapped[float] = mapped_column(Numeric(12, 6), server_default="0")
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
