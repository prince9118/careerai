"""Database engine, sessions and the RLS context plumbing.

Every transaction begins by copying the request's tenant context (``session.info["rls"]``)
into transaction-local Postgres settings (``app.user_id``, ``app.company_id`` ...). RLS
policies read those settings, so a query that forgets its tenant filter fails closed.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, MetaData, event, func, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, SessionTransaction, mapped_column
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.ids import uuid7

RLS_KEYS = ("user_id", "company_id", "candidate_id", "invite_token_hash")

_SET_RLS_SQL = text("SELECT " + ", ".join(f"set_config('app.{k}', :{k}, true)" for k in RLS_KEYS))

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: DateTime(timezone=True)}


class UUIDPk:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


def _rls_params(session: Session) -> dict[str, str]:
    ctx: dict[str, Any] = session.info.get("rls") or {}
    return {k: "" if ctx.get(k) is None else str(ctx[k]) for k in RLS_KEYS}


@event.listens_for(Session, "after_begin")
def _apply_rls(session: Session, transaction: SessionTransaction, connection: Connection) -> None:
    connection.execute(_SET_RLS_SQL, _rls_params(session))


async def set_rls(session: AsyncSession, **values: Any) -> None:
    """Update the tenant context; applies to the open transaction and all later ones."""
    unknown = set(values) - set(RLS_KEYS)
    if unknown:
        raise ValueError(f"unknown RLS keys: {unknown}")
    session.info.setdefault("rls", {}).update(values)
    if session.in_transaction():
        await session.execute(_SET_RLS_SQL, _rls_params(session.sync_session))


engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    poolclass=NullPool if settings.env == "test" or settings.db_null_pool else None,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
