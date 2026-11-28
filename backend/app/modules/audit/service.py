import uuid
from typing import Any

from sqlalchemy import Table, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.enums import ActorType
from app.modules.audit.models import AuditLog

_AUDIT_TABLE: Table = AuditLog.__table__  # type: ignore[assignment]


async def record(
    db: AsyncSession,
    ctx: RequestContext,
    action: str,
    *,
    target_type: str | None = None,
    target_id: uuid.UUID | str | None = None,
    metadata: dict[str, Any] | None = None,
    company_id: uuid.UUID | None = None,
    actor_type: ActorType = ActorType.user,
) -> None:
    """Append an audit entry inside the caller's transaction.

    Uses a Core INSERT without RETURNING: rows with no company are not visible under the
    SELECT policy, and RETURNING would trip RLS.
    """
    await db.execute(
        insert(_AUDIT_TABLE).values(
            company_id=company_id if company_id is not None else ctx.company_id,
            actor_user_id=ctx.user_id,
            actor_type=actor_type,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            metadata=metadata or {},
            ip=ctx.client.ip,
            user_agent=ctx.client.user_agent,
            request_id=ctx.client.request_id,
        )
    )
