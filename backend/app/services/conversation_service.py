"""The chat engine: stores messages, decides whether the AI replies, runs RAG, applies handoff rules."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError, NotFoundError, PlanLimitError
from app.core.logging import get_logger
from app.llm.base import ChatMessage, EmbeddingProvider, LLMError, LLMProvider
from app.models import Conversation, Message
from app.models.enums import ConversationChannel, ConversationStatus, MessageRole
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.agent import HandoffSettings
from app.services import handoff_rules
from app.services.agent_service import CachedAgent
from app.services.lead_service import enqueue_lead_analysis
from app.services.llm_usage_service import record_llm_usage
from app.services.plan_service import METRIC_AI_MESSAGES, METRIC_CONVERSATIONS, PlanService
from app.services.rag_service import AgentProfile, RAGService

logger = get_logger(__name__)

HANDOFF_REPLY = "I'm connecting you with a member of our team. They'll reply here as soon as they can."
AI_ERROR_REPLY = ("Sorry, I'm having trouble answering right now. Please try again in a moment, "
                  "or ask to talk to a person.")
LIMIT_REPLY = "Our assistant is unavailable right now. A member of our team will follow up with you."
CLOSED_STATUSES = {ConversationStatus.CLOSED, ConversationStatus.RESOLVED}


@dataclass
class ChatOutcome:
    conversation: Conversation
    customer_message: Message
    reply: Message | None
    handoff: bool


class ConversationService:
    def __init__(self, session: AsyncSession, llm: LLMProvider | None = None,
                 embedder: EmbeddingProvider | None = None):
        self.session = session
        self.repo = ConversationRepository(session)
        self.llm = llm
        self.embedder = embedder
        self.plans = PlanService(session)

    async def _open_conversation(self, agent: CachedAgent, conversation_id: uuid.UUID | None, *,
                                 channel: ConversationChannel, visitor_id: str | None,
                                 user_id: uuid.UUID | None) -> Conversation:
        if conversation_id is not None:
            conv = await self.repo.get(agent.organization_id, conversation_id, for_update=True)
            if conv is None or conv.agent_id != agent.id:
                raise NotFoundError("Conversation")
            if channel == ConversationChannel.WIDGET and conv.visitor_id != visitor_id:
                raise NotFoundError("Conversation")
            if conv.status in CLOSED_STATUSES:
                raise AppError("This conversation is closed. Start a new one.", code="conversation_closed")
            return conv
        await self.plans.check_conversations(agent.organization_id)
        conv = Conversation(organization_id=agent.organization_id, agent_id=agent.id, channel=channel,
                            visitor_id=visitor_id, started_by_user_id=user_id, status=ConversationStatus.OPEN,
                            ai_enabled=True, message_count=0)
        self.session.add(conv)
        await self.session.flush()
        await self.plans.increment(agent.organization_id, METRIC_CONVERSATIONS)
        return conv

    def _add_message(self, conv: Conversation, role: MessageRole, content: str, **extra) -> Message:
        msg = Message(organization_id=conv.organization_id, conversation_id=conv.id, role=role, content=content,
                      created_at=datetime.now(UTC), **extra)
        self.session.add(msg)
        conv.message_count = (conv.message_count or 0) + 1
        conv.last_message_at = msg.created_at
        return msg

    @staticmethod
    def _start_handoff(conv: Conversation, reason: str) -> None:
        conv.status = ConversationStatus.PENDING_HANDOFF
        conv.ai_enabled = False
        conv.handoff_reason = reason[:255]
        conv.handoff_requested_at = datetime.now(UTC)

    async def handle_customer_message(self, agent: CachedAgent, content: str, *, conversation_id: uuid.UUID | None,
                                      channel: ConversationChannel, visitor_id: str | None = None,
                                      user_id: uuid.UUID | None = None) -> ChatOutcome:
        if not agent.is_active:
            raise AppError("This assistant is not active", code="agent_inactive")

        # Step 1 (one transaction): conversation + customer message.
        try:
            conv = await self._open_conversation(agent, conversation_id, channel=channel, visitor_id=visitor_id,
                                                 user_id=user_id)
            customer_msg = self._add_message(conv, MessageRole.CUSTOMER, content)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        enqueue_lead_analysis(conv.id)

        # Step 2: a human owns the conversation -> the AI does not reply.
        if not conv.ai_enabled or conv.status in (ConversationStatus.PENDING_HANDOFF, ConversationStatus.HUMAN_ACTIVE):
            return ChatOutcome(conv, customer_msg, None, conv.status == ConversationStatus.PENDING_HANDOFF)

        handoff_settings = HandoffSettings.model_validate(agent.handoff_settings or {})
        decision = handoff_rules.check_customer_message(content, handoff_settings)
        if decision.handoff:
            self._start_handoff(conv, decision.reason or "Handoff requested")
            reply = self._add_message(conv, MessageRole.AI, HANDOFF_REPLY)
            await self.session.commit()
            return ChatOutcome(conv, customer_msg, reply, True)

        reply, handoff = await self._ai_reply(agent, conv, customer_msg, handoff_settings)
        return ChatOutcome(conv, customer_msg, reply, handoff)

    async def _ai_reply(self, agent: CachedAgent, conv: Conversation, customer_msg: Message,
                        handoff_settings: HandoffSettings) -> tuple[Message, bool]:
        assert self.llm is not None and self.embedder is not None
        try:
            await self.plans.check_ai_messages(agent.organization_id)
        except PlanLimitError:
            self._start_handoff(conv, "Monthly AI reply limit reached")
            reply = self._add_message(conv, MessageRole.AI, LIMIT_REPLY)
            await self.session.commit()
            return reply, True

        history_rows = await self.repo.recent_messages(conv.id, settings.rag_history_messages + 1)
        history = [ChatMessage("user" if m.role == MessageRole.CUSTOMER else "assistant", m.content)
                   for m in history_rows if m.id != customer_msg.id and m.role != MessageRole.SYSTEM]
        recent_conf = [m.confidence for m in history_rows if m.role == MessageRole.AI and m.confidence is not None]
        profile = AgentProfile(name=agent.name, business_name=agent.business_name, tone=agent.tone,
                               languages=tuple(agent.languages), instructions=agent.instructions)
        rag = RAGService(self.session, self.llm, self.embedder)
        try:
            answer = await rag.answer(organization_id=agent.organization_id,
                                      knowledge_base_ids=agent.knowledge_base_ids, agent=profile, history=history,
                                      question=customer_msg.content)
        except LLMError as exc:
            logger.warning("ai reply failed", extra={"conversation_id": str(conv.id), "error_code": exc.code})
            record_llm_usage(self.session, organization_id=agent.organization_id, provider=self.llm.name,
                             model=self.llm.model, purpose="chat", error_code=exc.code, agent_id=agent.id,
                             conversation_id=conv.id)
            reply = self._add_message(conv, MessageRole.AI, AI_ERROR_REPLY, confidence=0.0)
            await self.session.commit()
            return reply, False

        reply = self._add_message(
            conv, MessageRole.AI, answer.content, sources=answer.sources or None, confidence=answer.confidence,
            prompt_tokens=answer.llm.prompt_tokens if answer.llm else None,
            completion_tokens=answer.llm.completion_tokens if answer.llm else None,
            latency_ms=answer.llm.latency_ms if answer.llm else None)
        record_llm_usage(self.session, organization_id=agent.organization_id, provider=self.llm.name,
                         model=answer.llm.model if answer.llm else self.llm.model, purpose="chat", result=answer.llm,
                         agent_id=agent.id, conversation_id=conv.id)
        await self.plans.increment(agent.organization_id, METRIC_AI_MESSAGES)

        handoff = False
        decision = handoff_rules.check_ai_answer(answer.confidence, recent_conf, handoff_settings)
        if decision.handoff:
            handoff = True
            self._start_handoff(conv, decision.reason or "Low confidence")
            self._add_message(conv, MessageRole.SYSTEM, f"Conversation escalated to the team: {decision.reason}")
        await self.session.commit()
        return reply, handoff

    async def close(self, org_id: uuid.UUID, conversation_id: uuid.UUID, *, visitor_id: str | None = None,
                    agent_id: uuid.UUID | None = None) -> Conversation:
        conv = await self.repo.get(org_id, conversation_id, for_update=True)
        if conv is None or (visitor_id is not None and conv.visitor_id != visitor_id) or \
                (agent_id is not None and conv.agent_id != agent_id):
            raise NotFoundError("Conversation")
        if conv.status != ConversationStatus.CLOSED:
            conv.status = ConversationStatus.CLOSED
            conv.closed_at = datetime.now(UTC)
            conv.ai_enabled = False
            self._add_message(conv, MessageRole.SYSTEM, "Conversation closed.")
            await self.session.commit()
        return conv

    async def request_handoff(self, org_id: uuid.UUID, conversation_id: uuid.UUID, reason: str, *,
                              visitor_id: str | None = None, agent_id: uuid.UUID | None = None) -> Conversation:
        conv = await self.repo.get(org_id, conversation_id, for_update=True)
        if conv is None or (visitor_id is not None and conv.visitor_id != visitor_id) or \
                (agent_id is not None and conv.agent_id != agent_id):
            raise NotFoundError("Conversation")
        if conv.status in CLOSED_STATUSES:
            raise AppError("This conversation is closed", code="conversation_closed")
        if conv.status == ConversationStatus.OPEN:
            self._start_handoff(conv, reason)
            self._add_message(conv, MessageRole.AI, HANDOFF_REPLY)
            await self.session.commit()
        return conv
