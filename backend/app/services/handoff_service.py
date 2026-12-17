"""Human takeover of conversations.

States: open (AI replies) -> pending_handoff (waiting for a person, AI silent) -> human_active
(a person is replying, AI silent) -> resolved. The AI only replies again if a team member
explicitly hands the conversation back.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import OrgContext
from app.core.exceptions import AppError, NotFoundError, ValidationFailedError
from app.core.permissions import Permission, has_permission
from app.models import Conversation, ConversationNote, Membership, Message
from app.models.enums import ConversationStatus, MessageRole
from app.repositories.conversation_repository import ConversationRepository

FINAL = {ConversationStatus.CLOSED}


class HandoffService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = ConversationRepository(session)

    async def _get(self, ctx: OrgContext, conversation_id: uuid.UUID) -> Conversation:
        conv = await self.repo.get(ctx.organization_id, conversation_id, for_update=True)
        if conv is None:
            raise NotFoundError("Conversation")
        return conv

    def _system(self, conv: Conversation, text: str) -> None:
        now = datetime.now(UTC)
        self.session.add(Message(organization_id=conv.organization_id, conversation_id=conv.id,
                                 role=MessageRole.SYSTEM, content=text, created_at=now))
        conv.message_count = (conv.message_count or 0) + 1
        conv.last_message_at = now

    async def request(self, ctx: OrgContext, conversation_id: uuid.UUID, reason: str | None) -> Conversation:
        conv = await self._get(ctx, conversation_id)
        if conv.status in FINAL | {ConversationStatus.RESOLVED}:
            raise AppError("This conversation is already finished", code="conversation_closed")
        if conv.status == ConversationStatus.OPEN:
            conv.status = ConversationStatus.PENDING_HANDOFF
            conv.ai_enabled = False
            conv.handoff_reason = (reason or "Escalated by the team")[:255]
            conv.handoff_requested_at = datetime.now(UTC)
            self._system(conv, f"Escalated to the team by {ctx.user.full_name}.")
            await self.session.commit()
        return conv

    async def assign(self, ctx: OrgContext, conversation_id: uuid.UUID, user_id: uuid.UUID | None) -> Conversation:
        conv = await self._get(ctx, conversation_id)
        if conv.status in FINAL:
            raise AppError("This conversation is closed", code="conversation_closed")
        if user_id is not None:
            membership = (await self.session.execute(select(Membership).where(
                Membership.user_id == user_id, Membership.organization_id == ctx.organization_id))).scalar_one_or_none()
            if membership is None or not has_permission(membership.role, Permission.CONVERSATIONS_HANDLE):
                raise ValidationFailedError("That person cannot handle conversations", code="invalid_assignee")
        conv.assigned_user_id = user_id
        await self.session.commit()
        return conv

    async def take_over(self, ctx: OrgContext, conversation_id: uuid.UUID) -> Conversation:
        conv = await self._get(ctx, conversation_id)
        if conv.status in FINAL:
            raise AppError("This conversation is closed", code="conversation_closed")
        conv.status = ConversationStatus.HUMAN_ACTIVE
        conv.ai_enabled = False
        conv.assigned_user_id = ctx.user.id
        conv.resolved_at = None
        self._system(conv, f"{ctx.user.full_name} joined the conversation.")
        await self.session.commit()
        return conv

    async def reply(self, ctx: OrgContext, conversation_id: uuid.UUID, content: str) -> Message:
        conv = await self._get(ctx, conversation_id)
        if conv.status in FINAL:
            raise AppError("This conversation is closed", code="conversation_closed")
        if conv.status != ConversationStatus.HUMAN_ACTIVE:
            # Replying as a person takes the conversation over, so the AI cannot answer at the same time.
            conv.status = ConversationStatus.HUMAN_ACTIVE
            conv.ai_enabled = False
            conv.assigned_user_id = conv.assigned_user_id or ctx.user.id
        now = datetime.now(UTC)
        msg = Message(organization_id=conv.organization_id, conversation_id=conv.id, role=MessageRole.HUMAN,
                      content=content, author_user_id=ctx.user.id, created_at=now)
        self.session.add(msg)
        conv.message_count = (conv.message_count or 0) + 1
        conv.last_message_at = now
        await self.session.commit()
        return msg

    async def resolve(self, ctx: OrgContext, conversation_id: uuid.UUID) -> Conversation:
        conv = await self._get(ctx, conversation_id)
        if conv.status in FINAL:
            raise AppError("This conversation is closed", code="conversation_closed")
        conv.status = ConversationStatus.RESOLVED
        conv.resolved_at = datetime.now(UTC)
        conv.ai_enabled = False
        self._system(conv, f"Marked as resolved by {ctx.user.full_name}.")
        await self.session.commit()
        return conv

    async def reactivate_ai(self, ctx: OrgContext, conversation_id: uuid.UUID) -> Conversation:
        conv = await self._get(ctx, conversation_id)
        if conv.status in FINAL:
            raise AppError("This conversation is closed", code="conversation_closed")
        conv.status = ConversationStatus.OPEN
        conv.ai_enabled = True
        conv.handoff_reason = None
        conv.resolved_at = None
        self._system(conv, f"{ctx.user.full_name} handed the conversation back to the AI assistant.")
        await self.session.commit()
        return conv

    async def add_note(self, ctx: OrgContext, conversation_id: uuid.UUID, body: str) -> ConversationNote:
        conv = await self._get(ctx, conversation_id)
        note = ConversationNote(organization_id=conv.organization_id, conversation_id=conv.id,
                                author_id=ctx.user.id, body=body)
        self.session.add(note)
        await self.session.commit()
        return note

    async def notes(self, ctx: OrgContext, conversation_id: uuid.UUID) -> list[ConversationNote]:
        await self._get(ctx, conversation_id)
        result = await self.session.execute(
            select(ConversationNote).where(ConversationNote.conversation_id == conversation_id,
                                           ConversationNote.organization_id == ctx.organization_id)
            .order_by(ConversationNote.created_at))
        return list(result.scalars())
