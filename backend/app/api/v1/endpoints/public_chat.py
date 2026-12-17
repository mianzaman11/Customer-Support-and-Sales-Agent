"""Public endpoints used by the embeddable website widget.

No cookies or dashboard credentials are involved. The widget identifies the agent by its public key,
gets a short-lived visitor token, and can only read conversations that token started.
"""

import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Request

from app.core.config import settings
from app.core.dependencies import DbSession, client_ip
from app.core.exceptions import AuthenticationError, NotFoundError, PermissionDeniedError
from app.core.rate_limit import hit
from app.core.security import create_visitor_token, decode_visitor_token
from app.llm.factory import EmbedderDep, LLMDep
from app.models.enums import ConversationChannel, MessageRole
from app.schemas.agent import PublicAgentConfig
from app.schemas.chat import (
    PublicChatRequest,
    PublicChatResponse,
    PublicMessageOut,
    VisitorSessionRequest,
    VisitorSessionResponse,
)
from app.schemas.common import MessageResponse
from app.services.agent_service import CachedAgent, get_agent_by_public_key
from app.services.conversation_service import ConversationService
from app.utils.idempotency import run_idempotent

router = APIRouter(prefix="/public", tags=["public widget"])

VisitorToken = Annotated[str | None, Header(alias="X-Visitor-Token")]


async def _agent(db: DbSession, public_key: str, request: Request) -> CachedAgent:
    agent = await get_agent_by_public_key(db, public_key)
    if agent is None or not agent.is_active:
        raise NotFoundError("Agent")
    origin = (request.headers.get("origin") or "").rstrip("/")
    if agent.allowed_origins and origin not in agent.allowed_origins:
        raise PermissionDeniedError("This website is not allowed to use this assistant", code="origin_not_allowed")
    return agent


async def _visitor(db: DbSession, token: str | None, request: Request) -> tuple[CachedAgent, str]:
    if not token:
        raise AuthenticationError("Missing chat session", code="invalid_visitor_token")
    payload = decode_visitor_token(token)
    agent = await _agent_by_id(db, payload["agent"], request)
    return agent, payload["sub"]


async def _agent_by_id(db: DbSession, agent_id: str, request: Request) -> CachedAgent:
    from app.models import Agent

    agent_row = await db.get(Agent, uuid.UUID(agent_id))
    if agent_row is None:
        raise NotFoundError("Agent")
    return await _agent(db, agent_row.public_key, request)


def _public(msg) -> PublicMessageOut:
    return PublicMessageOut(id=msg.id, role=msg.role, content=msg.content, created_at=msg.created_at)


@router.get("/agents/{public_key}", response_model=PublicAgentConfig)
async def agent_config(public_key: str, request: Request, db: DbSession) -> PublicAgentConfig:
    await hit(f"public_cfg:{client_ip(request)}", 120, 60)
    agent = await _agent(db, public_key, request)
    return PublicAgentConfig(public_key=agent.public_key, name=agent.name, business_name=agent.business_name,
                             welcome_message=agent.welcome_message)


@router.post("/agents/{public_key}/sessions", response_model=VisitorSessionResponse)
async def start_session(public_key: str, body: VisitorSessionRequest, request: Request,
                        db: DbSession) -> VisitorSessionResponse:
    await hit(f"public_session:{client_ip(request)}", 30, 60)
    agent = await _agent(db, public_key, request)
    visitor_id = body.visitor_id or secrets.token_urlsafe(16)
    token, expires = create_visitor_token(agent.id, visitor_id)
    return VisitorSessionResponse(visitor_token=token, visitor_id=visitor_id, expires_at=expires)


@router.post("/chat/messages", response_model=PublicChatResponse)
async def send_public_message(body: PublicChatRequest, request: Request, db: DbSession, llm: LLMDep,
                              embedder: EmbedderDep, x_visitor_token: VisitorToken = None,
                              idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> dict:
    agent, visitor_id = await _visitor(db, x_visitor_token, request)
    await hit(f"public_chat_ip:{client_ip(request)}", settings.public_chat_rate_limit_per_minute, 60)
    await hit(f"public_chat_agent:{agent.id}", settings.public_chat_rate_limit_per_minute * 20, 60)

    async def handler() -> PublicChatResponse:
        outcome = await ConversationService(db, llm, embedder).handle_customer_message(
            agent, body.content, conversation_id=body.conversation_id, channel=ConversationChannel.WIDGET,
            visitor_id=visitor_id)
        return PublicChatResponse(conversation_id=outcome.conversation.id, status=outcome.conversation.status,
                                  customer_message=_public(outcome.customer_message),
                                  reply=_public(outcome.reply) if outcome.reply else None, handoff=outcome.handoff)

    result, _ = await run_idempotent(f"public_chat:{agent.id}:{visitor_id}", idempotency_key, body, handler)
    return result


@router.get("/chat/conversations/{conversation_id}/messages", response_model=list[PublicMessageOut])
async def public_messages(conversation_id: uuid.UUID, request: Request, db: DbSession,
                          x_visitor_token: VisitorToken = None) -> list[PublicMessageOut]:
    """Used by the widget to restore history and to poll for replies from a human agent."""
    agent, visitor_id = await _visitor(db, x_visitor_token, request)
    service = ConversationService(db)
    conv = await service.repo.get(agent.organization_id, conversation_id)
    if conv is None or conv.agent_id != agent.id or conv.visitor_id != visitor_id:
        raise NotFoundError("Conversation")
    return [_public(m) for m in await service.repo.all_messages(conv.id) if m.role != MessageRole.SYSTEM]


@router.post("/chat/conversations/{conversation_id}/handoff", response_model=MessageResponse)
async def public_request_human(conversation_id: uuid.UUID, request: Request, db: DbSession,
                               x_visitor_token: VisitorToken = None) -> MessageResponse:
    agent, visitor_id = await _visitor(db, x_visitor_token, request)
    await ConversationService(db).request_handoff(agent.organization_id, conversation_id, "Customer asked for a human",
                                                  visitor_id=visitor_id, agent_id=agent.id)
    return MessageResponse(message="A member of the team will join the conversation.")


@router.post("/chat/conversations/{conversation_id}/close", response_model=MessageResponse)
async def public_close(conversation_id: uuid.UUID, request: Request, db: DbSession,
                       x_visitor_token: VisitorToken = None) -> MessageResponse:
    agent, visitor_id = await _visitor(db, x_visitor_token, request)
    await ConversationService(db).close(agent.organization_id, conversation_id, visitor_id=visitor_id,
                                        agent_id=agent.id)
    return MessageResponse(message="Conversation closed.")
