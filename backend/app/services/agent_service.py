"""AI agent configuration, plan limits and a Redis cache for the public widget lookup."""

import json
import secrets
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import OrgContext
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.core.redis import get_redis
from app.models import Agent, KnowledgeBase
from app.schemas.agent import AgentCreate, AgentOut, AgentUpdate, HandoffSettings, LeadSettings
from app.services.plan_service import PlanService

CACHE_TTL_SECONDS = 300


def new_public_key() -> str:
    return "pk_" + secrets.token_urlsafe(24)


def embed_snippet(public_key: str) -> str:
    return (f'<script src="{settings.public_api_url}/widget.js" data-agent-key="{public_key}" '
            f'data-api-url="{settings.public_api_url}" defer></script>')


def to_out(agent: Agent) -> AgentOut:
    return AgentOut(
        id=agent.id, name=agent.name, description=agent.description, business_name=agent.business_name,
        welcome_message=agent.welcome_message, tone=agent.tone, languages=agent.languages,
        instructions=agent.instructions, knowledge_base_ids=[kb.id for kb in agent.knowledge_bases],
        lead_settings=LeadSettings.model_validate(agent.lead_settings or {}),
        handoff_settings=HandoffSettings.model_validate(agent.handoff_settings or {}),
        allowed_origins=agent.allowed_origins or [], is_active=agent.is_active, public_key=agent.public_key,
        embed_snippet=embed_snippet(agent.public_key), created_at=agent.created_at, updated_at=agent.updated_at)


@dataclass(frozen=True)
class CachedAgent:
    """Agent configuration as the chat engine needs it, cached in Redis by public key."""

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    business_name: str
    welcome_message: str
    tone: str
    languages: list[str]
    instructions: str | None
    knowledge_base_ids: list[uuid.UUID]
    lead_settings: dict
    handoff_settings: dict
    allowed_origins: list[str]
    is_active: bool
    public_key: str

    @classmethod
    def from_model(cls, a: Agent) -> "CachedAgent":
        return cls(a.id, a.organization_id, a.name, a.business_name, a.welcome_message, a.tone, list(a.languages),
                   a.instructions, [kb.id for kb in a.knowledge_bases], a.lead_settings or {},
                   a.handoff_settings or {}, list(a.allowed_origins or []), a.is_active, a.public_key)

    def to_json(self) -> str:
        data = self.__dict__ | {"id": str(self.id), "organization_id": str(self.organization_id),
                                "knowledge_base_ids": [str(k) for k in self.knowledge_base_ids]}
        return json.dumps(data)

    @classmethod
    def from_json(cls, raw: str) -> "CachedAgent":
        d = json.loads(raw)
        d["id"] = uuid.UUID(d["id"])
        d["organization_id"] = uuid.UUID(d["organization_id"])
        d["knowledge_base_ids"] = [uuid.UUID(k) for k in d["knowledge_base_ids"]]
        return cls(**d)


def _cache_key(public_key: str) -> str:
    return f"agent:pk:{public_key}"


class AgentService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _load_kbs(self, ctx: OrgContext, ids: list[uuid.UUID]) -> list[KnowledgeBase]:
        if not ids:
            return []
        result = await self.session.execute(
            select(KnowledgeBase).where(KnowledgeBase.id.in_(ids),
                                        KnowledgeBase.organization_id == ctx.organization_id))
        kbs = list(result.scalars())
        if len(kbs) != len(set(ids)):
            raise ValidationFailedError("One or more knowledge bases were not found", code="invalid_knowledge_base")
        return kbs

    @staticmethod
    def _check_thresholds(lead: LeadSettings) -> None:
        if lead.warm_threshold >= lead.hot_threshold:
            raise ValidationFailedError("warm_threshold must be lower than hot_threshold")

    async def create(self, ctx: OrgContext, data: AgentCreate) -> Agent:
        await PlanService(self.session).check_agents(ctx.organization_id)
        self._check_thresholds(data.lead_settings)
        agent = Agent(organization_id=ctx.organization_id, public_key=new_public_key(),
                      **data.model_dump(exclude={"knowledge_base_ids", "lead_settings", "handoff_settings"}),
                      lead_settings=data.lead_settings.model_dump(),
                      handoff_settings=data.handoff_settings.model_dump())
        agent.knowledge_bases = await self._load_kbs(ctx, data.knowledge_base_ids)
        self.session.add(agent)
        await self.session.commit()
        return await self.get(ctx, agent.id)

    async def list(self, ctx: OrgContext) -> list[Agent]:
        result = await self.session.execute(
            select(Agent).where(Agent.organization_id == ctx.organization_id).order_by(Agent.created_at))
        return list(result.scalars())

    async def count(self, ctx: OrgContext) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(Agent).where(Agent.organization_id == ctx.organization_id))
        return result.scalar_one()

    async def get(self, ctx: OrgContext, agent_id: uuid.UUID) -> Agent:
        result = await self.session.execute(
            select(Agent).where(Agent.id == agent_id, Agent.organization_id == ctx.organization_id)
            .execution_options(populate_existing=True))
        agent = result.scalar_one_or_none()
        if agent is None:
            raise NotFoundError("Agent")
        return agent

    async def update(self, ctx: OrgContext, agent_id: uuid.UUID, data: AgentUpdate) -> Agent:
        agent = await self.get(ctx, agent_id)
        changes = data.model_dump(exclude_unset=True, exclude={"knowledge_base_ids", "lead_settings",
                                                               "handoff_settings"})
        for key, value in changes.items():
            if value is not None or key in ("description", "instructions"):
                setattr(agent, key, value)
        if data.lead_settings is not None:
            self._check_thresholds(data.lead_settings)
            agent.lead_settings = data.lead_settings.model_dump()
        if data.handoff_settings is not None:
            agent.handoff_settings = data.handoff_settings.model_dump()
        if data.knowledge_base_ids is not None:
            agent.knowledge_bases = await self._load_kbs(ctx, data.knowledge_base_ids)
        await self.session.commit()
        await invalidate_agent_cache(agent.public_key)
        return await self.get(ctx, agent.id)

    async def rotate_key(self, ctx: OrgContext, agent_id: uuid.UUID) -> Agent:
        agent = await self.get(ctx, agent_id)
        old = agent.public_key
        agent.public_key = new_public_key()
        await self.session.commit()
        await invalidate_agent_cache(old)
        return await self.get(ctx, agent.id)

    async def delete(self, ctx: OrgContext, agent_id: uuid.UUID) -> None:
        agent = await self.get(ctx, agent_id)
        key = agent.public_key
        await self.session.delete(agent)
        await self.session.commit()
        await invalidate_agent_cache(key)


async def invalidate_agent_cache(public_key: str) -> None:
    await get_redis().delete(_cache_key(public_key))


async def get_agent_by_public_key(session: AsyncSession, public_key: str) -> CachedAgent | None:
    """Cache-aside lookup used on every widget message."""
    redis = get_redis()
    cached = await redis.get(_cache_key(public_key))
    if cached:
        return CachedAgent.from_json(cached)
    result = await session.execute(select(Agent).where(Agent.public_key == public_key))
    agent = result.scalar_one_or_none()
    if agent is None:
        return None
    data = CachedAgent.from_model(agent)
    await redis.set(_cache_key(public_key), data.to_json(), ex=CACHE_TTL_SECONDS)
    return data
