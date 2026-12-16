import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Lead, Message
from app.models.enums import ConversationChannel, ConversationStatus


class ConversationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, org_id: uuid.UUID, conversation_id: uuid.UUID, *, for_update: bool = False
                  ) -> Conversation | None:
        stmt = select(Conversation).where(Conversation.id == conversation_id, Conversation.organization_id == org_id)
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt.execution_options(populate_existing=True))).scalar_one_or_none()

    async def recent_messages(self, conversation_id: uuid.UUID, limit: int) -> list[Message]:
        result = await self.session.execute(
            select(Message).where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc()).limit(limit))
        return list(reversed(result.scalars().all()))

    async def all_messages(self, conversation_id: uuid.UUID) -> list[Message]:
        result = await self.session.execute(
            select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at, Message.id))
        return list(result.scalars())

    def list_query(self, org_id: uuid.UUID, *, status: ConversationStatus | None, agent_id: uuid.UUID | None,
                   channel: ConversationChannel | None, assigned_user_id: uuid.UUID | None,
                   search: str | None) -> Select:
        stmt = (select(Conversation, Lead.temperature)
                .outerjoin(Lead, Lead.conversation_id == Conversation.id)
                .where(Conversation.organization_id == org_id))
        if status:
            stmt = stmt.where(Conversation.status == status)
        if agent_id:
            stmt = stmt.where(Conversation.agent_id == agent_id)
        if channel:
            stmt = stmt.where(Conversation.channel == channel)
        if assigned_user_id:
            stmt = stmt.where(Conversation.assigned_user_id == assigned_user_id)
        if search:
            term = f"%{search.replace('%', '').replace('_', '')}%"
            stmt = stmt.where(Conversation.id.in_(
                select(Message.conversation_id).where(Message.organization_id == org_id, Message.content.ilike(term))))
        return stmt

    async def last_previews(self, conversation_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not conversation_ids:
            return {}
        ranked = (select(Message.conversation_id, Message.content,
                         func.row_number().over(partition_by=Message.conversation_id,
                                                order_by=Message.created_at.desc()).label("rn"))
                  .where(Message.conversation_id.in_(conversation_ids)).subquery())
        rows = await self.session.execute(select(ranked.c.conversation_id, ranked.c.content).where(ranked.c.rn == 1))
        return {r.conversation_id: r.content[:160] for r in rows}
