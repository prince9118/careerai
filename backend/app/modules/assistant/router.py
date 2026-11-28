import json
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.core.context import DB, CurrentContext, RequestContext
from app.core.errors import forbidden, not_found
from app.core.permissions import Permission as P
from app.core.rate_limit import enforce
from app.modules.assistant import runtime
from app.modules.assistant.models import AgentMemory, Conversation, Message, PendingAction

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ConversationOut(BaseModel):
    id: uuid.UUID
    agent_type: str
    title: str
    updated_at: datetime


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    cards: list[dict[str, Any]] | None
    created_at: datetime


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ActionOut(BaseModel):
    id: uuid.UUID
    tool_name: str
    status: str
    preview: dict[str, Any]
    result: dict[str, Any] | None


class MemoryOut(BaseModel):
    id: uuid.UUID
    content: str
    created_at: datetime


def _require_assistant(ctx: RequestContext) -> str:
    agent = runtime.agent_type(ctx)
    needed = P.assistant_career if agent == "career" else P.assistant_recruiter
    if not ctx.has(needed):
        raise forbidden(
            "The assistant isn't available for this account yet", code="assistant_unavailable"
        )
    return agent


async def _conversation(db: DB, ctx: RequestContext, conv_id: uuid.UUID) -> Conversation:
    conv = await db.get(Conversation, conv_id)
    # Recruiters only see conversations from their current company.
    if (
        conv is None
        or conv.user_id != ctx.user_id
        or (conv.company_id and conv.company_id != ctx.company_id)
    ):
        raise not_found("Conversation")
    return conv


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(ctx: CurrentContext, db: DB) -> ConversationOut:
    agent = _require_assistant(ctx)
    conv = Conversation(user_id=ctx.user_id, agent_type=agent, company_id=ctx.company_id)
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationOut.model_validate(conv, from_attributes=True)


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(ctx: CurrentContext, db: DB) -> list[ConversationOut]:
    agent = _require_assistant(ctx)
    stmt = select(Conversation).where(
        Conversation.user_id == ctx.user_id, Conversation.agent_type == agent
    )
    if ctx.company_id:
        stmt = stmt.where(Conversation.company_id == ctx.company_id)
    rows = (await db.scalars(stmt.order_by(Conversation.updated_at.desc()).limit(50))).all()
    return [ConversationOut.model_validate(c, from_attributes=True) for c in rows]


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: uuid.UUID,
    ctx: CurrentContext,
    db: DB,
    limit: int = Query(default=100, ge=1, le=200),
) -> list[MessageOut]:
    _require_assistant(ctx)
    conv = await _conversation(db, ctx, conversation_id)
    rows = (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id, Message.role.in_(["user", "assistant"]))
            .order_by(Message.created_at)
            .limit(limit)
        )
    ).all()
    # Refresh the status of any action cards so reloaded chats show what happened.
    action_ids = [
        uuid.UUID(c["id"]) for m in rows for c in (m.cards or []) if c.get("type") == "action"
    ]
    statuses = (
        dict(
            (
                await db.execute(
                    select(PendingAction.id, PendingAction.status).where(
                        PendingAction.id.in_(action_ids)
                    )
                )
            ).all()
        )
        if action_ids
        else {}
    )
    out = []
    for m in rows:
        cards = [
            c | {"status": statuses.get(uuid.UUID(c["id"]), c.get("status"))}
            if c.get("type") == "action"
            else c
            for c in (m.cards or [])
        ] or None
        out.append(
            MessageOut(
                id=m.id, role=m.role, content=m.content, cards=cards, created_at=m.created_at
            )
        )
    return out


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: uuid.UUID, ctx: CurrentContext, db: DB) -> None:
    conv = await _conversation(db, ctx, conversation_id)
    await db.delete(conv)
    await db.commit()


@router.post("/conversations/{conversation_id}/messages")
async def post_message(
    conversation_id: uuid.UUID, data: MessageIn, request: Request, ctx: CurrentContext, db: DB
) -> StreamingResponse:
    """Server-sent events: tool.started, tool.completed, action.proposed, message.delta,
    message.completed, error."""
    _require_assistant(ctx)
    await enforce(request, "ai", str(ctx.user_id))
    conv = await _conversation(db, ctx, conversation_id)

    async def stream() -> AsyncIterator[str]:
        try:
            async for ev in runtime.handle_message(db, ctx, conv, data.content):
                yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'], default=str)}\n\n"
        except Exception:  # surface a clean error event; details are logged server-side
            import logging

            logging.getLogger(__name__).exception("assistant turn failed")
            await db.rollback()
            yield 'event: error\ndata: {"code": "assistant_error", "detail": "Something went wrong."}\n\n'

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/actions/{action_id}/confirm", response_model=ActionOut)
async def confirm_action(action_id: uuid.UUID, ctx: CurrentContext, db: DB) -> ActionOut:
    _require_assistant(ctx)
    a = await runtime.confirm(db, ctx, action_id)
    return ActionOut(
        id=a.id, tool_name=a.tool_name, status=a.status, preview=a.preview, result=a.result
    )


@router.post("/actions/{action_id}/cancel", response_model=ActionOut)
async def cancel_action(action_id: uuid.UUID, ctx: CurrentContext, db: DB) -> ActionOut:
    _require_assistant(ctx)
    a = await runtime.cancel(db, ctx, action_id)
    return ActionOut(
        id=a.id, tool_name=a.tool_name, status=a.status, preview=a.preview, result=a.result
    )


@router.get("/memories", response_model=list[MemoryOut])
async def memories(ctx: CurrentContext, db: DB) -> list[MemoryOut]:
    rows = (
        await db.scalars(
            select(AgentMemory)
            .where(AgentMemory.user_id == ctx.user_id)
            .order_by(AgentMemory.created_at.desc())
        )
    ).all()
    return [MemoryOut(id=m.id, content=m.content, created_at=m.created_at) for m in rows]


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: uuid.UUID, ctx: CurrentContext, db: DB) -> None:
    await db.execute(
        delete(AgentMemory).where(AgentMemory.id == memory_id, AgentMemory.user_id == ctx.user_id)
    )
    await db.commit()
