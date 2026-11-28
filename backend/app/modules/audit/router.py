import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.core.context import DB, RequestContext, require_company
from app.core.enums import ActorType
from app.core.pagination import Page, decode_cursor, encode_cursor
from app.core.permissions import Permission
from app.modules.audit.models import AuditLog
from app.modules.identity.models import User

router = APIRouter(tags=["audit"])


class AuditActor(BaseModel):
    type: ActorType
    user_id: uuid.UUID | None
    name: str | None


class AuditEntry(BaseModel):
    id: int
    actor: AuditActor
    action: str
    target_type: str | None
    target_id: str | None
    metadata: dict[str, Any]
    ip: str | None
    created_at: datetime


@router.get("/company/audit-logs", response_model=Page[AuditEntry])
async def list_audit_logs(
    ctx: Annotated[RequestContext, Depends(require_company(Permission.audit_view))],
    db: DB,
    actor_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=64),
    target_type: str | None = Query(default=None, max_length=64),
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = None,
) -> Page[AuditEntry]:
    stmt = (
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.company_id == ctx.company_id)
    )
    if actor_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if target_type:
        stmt = stmt.where(AuditLog.target_type == target_type)
    if from_:
        stmt = stmt.where(AuditLog.created_at >= from_)
    if to:
        stmt = stmt.where(AuditLog.created_at < to)
    if (c := decode_cursor(cursor)) is not None:
        stmt = stmt.where(AuditLog.id < int(c.get("id", 0)))
    rows = (await db.execute(stmt.order_by(AuditLog.id.desc()).limit(limit + 1))).all()

    items = [
        AuditEntry(
            id=log.id,
            actor=AuditActor(type=log.actor_type, user_id=log.actor_user_id, name=name),
            action=log.action,
            target_type=log.target_type,
            target_id=log.target_id,
            metadata=log.meta,
            ip=str(log.ip) if log.ip else None,
            created_at=log.created_at,
        )
        for log, name in rows[:limit]
    ]
    next_cursor = encode_cursor({"id": items[-1].id}) if len(rows) > limit else None
    return Page[AuditEntry](items=items, next_cursor=next_cursor)
