"""Authenticated chat used from the dashboard to test an agent."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.core.dependencies import DbSession, OrgContext, require
from app.core.permissions import Permission
from app.llm.factory import EmbedderDep, LLMDep
from app.models.enums import ConversationChannel
from app.schemas.chat import ChatResponse, DashboardChatRequest, MessageOut
from app.services.agent_service import AgentService, CachedAgent
from app.services.conversation_service import ConversationService
from app.utils.idempotency import run_idempotent

router = APIRouter(prefix="/chat", tags=["chat"])

CanChat = Annotated[OrgContext, Depends(require(Permission.CHAT_TEST))]


@router.post("/messages", response_model=ChatResponse)
async def send_message(body: DashboardChatRequest, ctx: CanChat, db: DbSession, llm: LLMDep, embedder: EmbedderDep,
                       idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> dict:
    """Send a message and get the agent's reply. Send an `Idempotency-Key` header so a retried request
    returns the first reply instead of posting the message twice."""
    agent = CachedAgent.from_model(await AgentService(db).get(ctx, body.agent_id))

    async def handler() -> ChatResponse:
        outcome = await ConversationService(db, llm, embedder).handle_customer_message(
            agent, body.content, conversation_id=body.conversation_id, channel=ConversationChannel.DASHBOARD,
            user_id=ctx.user.id)
        conv = outcome.conversation
        return ChatResponse(conversation_id=conv.id, status=conv.status, ai_enabled=conv.ai_enabled,
                            customer_message=MessageOut.model_validate(outcome.customer_message),
                            reply=MessageOut.model_validate(outcome.reply) if outcome.reply else None,
                            handoff=outcome.handoff)

    body_out, _ = await run_idempotent(f"chat:{ctx.organization_id}:{ctx.user.id}", idempotency_key, body, handler)
    return body_out
