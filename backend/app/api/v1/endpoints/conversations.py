import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.dependencies import DbSession, OrgContext, require
from app.core.exceptions import NotFoundError
from app.core.permissions import Permission
from app.models import Conversation
from app.models.enums import ConversationChannel, ConversationStatus
from app.schemas.chat import (
    AssignRequest,
    ConversationDetail,
    ConversationOut,
    HandoffRequest,
    HumanReplyRequest,
    MessageOut,
    NoteCreate,
    NoteOut,
)
from app.schemas.common import Page
from app.services.conversation_service import ConversationService
from app.services.handoff_service import HandoffService
from app.utils.pagination import PageParams, apply_date_range, apply_sort, page_params

router = APIRouter(prefix="/conversations", tags=["conversations"])

CanRead = Annotated[OrgContext, Depends(require(Permission.CONVERSATIONS_READ))]
CanHandle = Annotated[OrgContext, Depends(require(Permission.CONVERSATIONS_HANDLE))]


def conversation_out(conv: Conversation, temperature: str | None = None, preview: str | None = None
                     ) -> ConversationOut:
    out = ConversationOut.model_validate(conv)
    out.lead_temperature = temperature
    out.last_message_preview = preview
    return out


@router.get("", response_model=Page[ConversationOut])
async def list_conversations(
    ctx: CanRead, db: DbSession, params: Annotated[PageParams, Depends(page_params)],
    status: ConversationStatus | None = None, agent_id: uuid.UUID | None = None,
    channel: ConversationChannel | None = None, assigned_to_me: bool = False,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[ConversationOut]:
    service = ConversationService(db)
    stmt = service.repo.list_query(ctx.organization_id, status=status, agent_id=agent_id, channel=channel,
                                   assigned_user_id=ctx.user.id if assigned_to_me else None, search=search)
    stmt = apply_date_range(stmt, Conversation.created_at, params)
    stmt = apply_sort(stmt, params.sort, {"last_message_at": Conversation.last_message_at,
                                          "created_at": Conversation.created_at,
                                          "message_count": Conversation.message_count},
                      Conversation.last_message_at.desc().nulls_last())
    total = (await db.execute(select(func.count()).select_from(stmt.order_by(None).subquery()))).scalar_one()
    rows = (await db.execute(stmt.limit(params.limit).offset(params.offset))).all()
    previews = await service.repo.last_previews([r[0].id for r in rows])
    items = [conversation_out(conv, temp, previews.get(conv.id)) for conv, temp in rows]
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID, ctx: CanRead, db: DbSession) -> ConversationDetail:
    service = ConversationService(db)
    conv = await service.repo.get(ctx.organization_id, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation")
    messages = await service.repo.all_messages(conv.id)
    base = conversation_out(conv)
    return ConversationDetail(**base.model_dump(), messages=[MessageOut.model_validate(m) for m in messages])


@router.post("/{conversation_id}/close", response_model=ConversationOut)
async def close_conversation(conversation_id: uuid.UUID, ctx: CanHandle, db: DbSession) -> ConversationOut:
    return conversation_out(await ConversationService(db).close(ctx.organization_id, conversation_id))


@router.post("/{conversation_id}/handoff", response_model=ConversationOut)
async def handoff(conversation_id: uuid.UUID, body: HandoffRequest, ctx: CanHandle, db: DbSession) -> ConversationOut:
    """Escalate to the team: the AI stops replying until someone hands it back."""
    return conversation_out(await HandoffService(db).request(ctx, conversation_id, body.reason))


@router.post("/{conversation_id}/assign", response_model=ConversationOut)
async def assign(conversation_id: uuid.UUID, body: AssignRequest, ctx: CanHandle, db: DbSession) -> ConversationOut:
    return conversation_out(await HandoffService(db).assign(ctx, conversation_id, body.user_id))


@router.post("/{conversation_id}/take-over", response_model=ConversationOut)
async def take_over(conversation_id: uuid.UUID, ctx: CanHandle, db: DbSession) -> ConversationOut:
    return conversation_out(await HandoffService(db).take_over(ctx, conversation_id))


@router.post("/{conversation_id}/messages", response_model=MessageOut, status_code=201)
async def human_reply(conversation_id: uuid.UUID, body: HumanReplyRequest, ctx: CanHandle,
                      db: DbSession) -> MessageOut:
    return MessageOut.model_validate(await HandoffService(db).reply(ctx, conversation_id, body.content))


@router.post("/{conversation_id}/resolve", response_model=ConversationOut)
async def resolve(conversation_id: uuid.UUID, ctx: CanHandle, db: DbSession) -> ConversationOut:
    return conversation_out(await HandoffService(db).resolve(ctx, conversation_id))


@router.post("/{conversation_id}/reactivate-ai", response_model=ConversationOut)
async def reactivate_ai(conversation_id: uuid.UUID, ctx: CanHandle, db: DbSession) -> ConversationOut:
    return conversation_out(await HandoffService(db).reactivate_ai(ctx, conversation_id))


@router.get("/{conversation_id}/notes", response_model=list[NoteOut])
async def list_notes(conversation_id: uuid.UUID, ctx: CanRead, db: DbSession) -> list[NoteOut]:
    return [NoteOut.model_validate(n) for n in await HandoffService(db).notes(ctx, conversation_id)]


@router.post("/{conversation_id}/notes", response_model=NoteOut, status_code=201)
async def add_note(conversation_id: uuid.UUID, body: NoteCreate, ctx: CanHandle, db: DbSession) -> NoteOut:
    return NoteOut.model_validate(await HandoffService(db).add_note(ctx, conversation_id, body.body))
