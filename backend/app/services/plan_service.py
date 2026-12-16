"""Plan limits and monthly usage counters."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PlanLimitError
from app.core.plans import Plan, get_plan
from app.models import Agent, Document, Membership, Subscription, UsageCounter
from app.models.enums import PlanCode, SubscriptionStatus

METRIC_CONVERSATIONS = "conversations"
METRIC_AI_MESSAGES = "ai_messages"
METRIC_STORAGE_BYTES = "storage_bytes"


def current_period(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).strftime("%Y-%m")


class PlanService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_plan(self, org_id: uuid.UUID) -> Plan:
        sub = (await self.session.execute(
            select(Subscription).where(Subscription.organization_id == org_id))).scalar_one_or_none()
        if sub is None or sub.status in (SubscriptionStatus.CANCELED,):
            return get_plan(PlanCode.FREE)
        return get_plan(sub.plan)

    async def _count(self, model, org_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(model).where(model.organization_id == org_id))
        return result.scalar_one()

    async def usage(self, org_id: uuid.UUID, metric: str, period: str | None = None) -> int:
        result = await self.session.execute(
            select(UsageCounter.count).where(UsageCounter.organization_id == org_id,
                                             UsageCounter.metric == metric,
                                             UsageCounter.period == (period or current_period())))
        return result.scalar_one_or_none() or 0

    async def increment(self, org_id: uuid.UUID, metric: str, amount: int = 1) -> None:
        """Atomic upsert, safe under concurrency."""
        stmt = insert(UsageCounter).values(organization_id=org_id, metric=metric, period=current_period(),
                                           count=amount)
        stmt = stmt.on_conflict_do_update(
            index_elements=["organization_id", "metric", "period"],
            set_={"count": UsageCounter.count + amount, "updated_at": func.now()})
        await self.session.execute(stmt)

    @staticmethod
    def _enforce(limit: int | None, current: int, label: str, adding: int = 1) -> None:
        if limit is not None and current + adding > limit:
            raise PlanLimitError(f"Your plan allows {limit} {label}. Upgrade to add more.",
                                 details={"limit": limit, "current": current, "resource": label})

    async def check_agents(self, org_id: uuid.UUID) -> None:
        plan = await self.get_plan(org_id)
        self._enforce(plan.limits.agents, await self._count(Agent, org_id), "agents")

    async def check_team_members(self, org_id: uuid.UUID) -> None:
        plan = await self.get_plan(org_id)
        self._enforce(plan.limits.team_members, await self._count(Membership, org_id), "team members")

    async def check_documents(self, org_id: uuid.UUID, new_bytes: int) -> None:
        plan = await self.get_plan(org_id)
        self._enforce(plan.limits.documents, await self._count(Document, org_id), "documents")
        if plan.limits.storage_mb is not None:
            used = (await self.session.execute(
                select(func.coalesce(func.sum(Document.size_bytes), 0))
                .where(Document.organization_id == org_id))).scalar_one()
            if used + new_bytes > plan.limits.storage_mb * 1024 * 1024:
                raise PlanLimitError(f"Your plan allows {plan.limits.storage_mb} MB of documents.",
                                     details={"limit_mb": plan.limits.storage_mb, "used_bytes": used})

    async def check_conversations(self, org_id: uuid.UUID) -> None:
        plan = await self.get_plan(org_id)
        self._enforce(plan.limits.monthly_conversations, await self.usage(org_id, METRIC_CONVERSATIONS),
                      "conversations per month")

    async def check_ai_messages(self, org_id: uuid.UUID) -> None:
        plan = await self.get_plan(org_id)
        self._enforce(plan.limits.monthly_ai_messages, await self.usage(org_id, METRIC_AI_MESSAGES),
                      "AI replies per month")
