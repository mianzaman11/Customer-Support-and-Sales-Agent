"""Dashboard metrics computed from the database (never hard-coded).

Live numbers come from aggregate queries on indexed columns. Day-by-day series read the
`daily_metrics` table that the analytics worker fills, plus a live figure for today.
"""

import json
import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Date, cast, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.plans import Plan
from app.core.redis import get_redis
from app.models import Conversation, DailyMetric, Lead, LLMUsage, Message, Organization
from app.models.enums import ConversationStatus, LeadStatus, LeadTemperature, MessageRole
from app.services.plan_service import METRIC_AI_MESSAGES, METRIC_CONVERSATIONS, PlanService

CACHE_SECONDS = 60
ACTIVE = (ConversationStatus.OPEN, ConversationStatus.PENDING_HANDOFF, ConversationStatus.HUMAN_ACTIVE)
SERIES_METRICS = ("conversations", "handoffs", "leads", "ai_messages")


def _bounds(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    return (datetime.combine(date_from, time.min, tzinfo=UTC),
            datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC))


async def compute_day(session: AsyncSession, org_id: uuid.UUID, day: date) -> dict[str, float]:
    start, end = _bounds(day, day)
    conv = (await session.execute(select(
        func.count(),
        func.count().filter(Conversation.handoff_requested_at.is_not(None)),
    ).where(Conversation.organization_id == org_id, Conversation.created_at >= start,
            Conversation.created_at < end))).one()
    leads = (await session.execute(select(func.count()).select_from(Lead).where(
        Lead.organization_id == org_id, Lead.created_at >= start, Lead.created_at < end))).scalar_one()
    ai = (await session.execute(select(func.count()).select_from(Message).where(
        Message.organization_id == org_id, Message.role == MessageRole.AI, Message.created_at >= start,
        Message.created_at < end))).scalar_one()
    return {"conversations": conv[0], "handoffs": conv[1], "leads": leads, "ai_messages": ai}


async def aggregate_day(session: AsyncSession, day: date) -> int:
    """Writes one row per organization and metric for `day`. Re-running it updates the same rows."""
    org_ids = (await session.execute(select(Organization.id))).scalars().all()
    for org_id in org_ids:
        values = await compute_day(session, org_id, day)
        for metric, value in values.items():
            stmt = insert(DailyMetric).values(organization_id=org_id, day=day, metric=metric, value=value)
            await session.execute(stmt.on_conflict_do_update(
                index_elements=["organization_id", "day", "metric"], set_={"value": stmt.excluded.value}))
    await session.commit()
    return len(org_ids)


class AnalyticsService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def overview(self, org_id: uuid.UUID, date_from: date, date_to: date) -> dict:
        cache_key = f"analytics:overview:{org_id}:{date_from}:{date_to}"
        redis = get_redis()
        if cached := await redis.get(cache_key):
            return json.loads(cached)
        start, end = _bounds(date_from, date_to)
        in_range = (Conversation.organization_id == org_id, Conversation.created_at >= start,
                    Conversation.created_at < end)

        conv = (await self.session.execute(select(
            func.count(),
            func.count().filter(Conversation.status.in_(ACTIVE)),
            func.count().filter(Conversation.status == ConversationStatus.RESOLVED),
            func.count().filter(Conversation.status == ConversationStatus.CLOSED),
            func.count().filter(Conversation.status == ConversationStatus.PENDING_HANDOFF),
            func.count().filter(Conversation.handoff_requested_at.is_not(None)),
        ).where(*in_range))).one()

        lead = (await self.session.execute(select(
            func.count(),
            func.count().filter(Lead.temperature.in_([LeadTemperature.WARM, LeadTemperature.HOT])
                                | (Lead.status == LeadStatus.QUALIFIED)),
            func.count().filter(Lead.temperature == LeadTemperature.HOT),
            func.coalesce(func.avg(Lead.score), 0),
        ).where(Lead.organization_id == org_id, Lead.created_at >= start, Lead.created_at < end))).one()

        ai = (await self.session.execute(select(
            func.count().filter(Message.role == MessageRole.AI),
            func.count().filter(Message.role == MessageRole.CUSTOMER),
            func.count().filter(Message.role == MessageRole.HUMAN),
            func.coalesce(func.avg(Message.latency_ms).filter(Message.role == MessageRole.AI), 0),
            func.coalesce(func.avg(Message.confidence).filter(Message.role == MessageRole.AI), 0),
            func.count().filter((Message.role == MessageRole.AI) & (Message.confidence < 0.3)),
        ).where(Message.organization_id == org_id, Message.created_at >= start, Message.created_at < end))).one()

        usage = (await self.session.execute(select(
            func.coalesce(func.sum(LLMUsage.prompt_tokens), 0), func.coalesce(func.sum(LLMUsage.completion_tokens), 0),
            func.sum(LLMUsage.cost_usd), func.count().filter(LLMUsage.success.is_(False)), func.count(),
        ).where(LLMUsage.organization_id == org_id, LLMUsage.created_at >= start, LLMUsage.created_at < end))).one()

        plans = PlanService(self.session)
        plan: Plan = await plans.get_plan(org_id)
        result = {
            "range": {"from": date_from.isoformat(), "to": date_to.isoformat()},
            "conversations": {"total": conv[0], "active": conv[1], "resolved": conv[2], "closed": conv[3],
                              "pending_handoff": conv[4], "escalated": conv[5],
                              "handoff_rate": round(conv[5] / conv[0], 4) if conv[0] else 0.0},
            "leads": {"total": lead[0], "qualified": lead[1], "hot": lead[2], "average_score": round(float(lead[3]), 1),
                      "conversion_rate": round(lead[0] / conv[0], 4) if conv[0] else 0.0},
            "ai": {"replies": ai[0], "customer_messages": ai[1], "human_replies": ai[2],
                   "avg_latency_ms": round(float(ai[3])), "avg_confidence": round(float(ai[4]), 3),
                   "low_confidence_replies": ai[5], "prompt_tokens": int(usage[0]), "completion_tokens": int(usage[1]),
                   "cost_usd": float(usage[2]) if usage[2] is not None else None,
                   "error_rate": round(usage[3] / usage[4], 4) if usage[4] else 0.0},
            "usage": {"plan": plan.code.value,
                      "conversations_this_month": await plans.usage(org_id, METRIC_CONVERSATIONS),
                      "conversations_limit": plan.limits.monthly_conversations,
                      "ai_messages_this_month": await plans.usage(org_id, METRIC_AI_MESSAGES),
                      "ai_messages_limit": plan.limits.monthly_ai_messages},
            "recent_activity": await self.recent_activity(org_id),
        }
        await redis.set(cache_key, json.dumps(result, default=str), ex=CACHE_SECONDS)
        return result

    async def recent_activity(self, org_id: uuid.UUID, limit: int = 10) -> list[dict]:
        rows = (await self.session.execute(
            select(Conversation.id, Conversation.status, Conversation.channel, Conversation.last_message_at,
                   Lead.temperature)
            .outerjoin(Lead, Lead.conversation_id == Conversation.id)
            .where(Conversation.organization_id == org_id, Conversation.last_message_at.is_not(None))
            .order_by(Conversation.last_message_at.desc()).limit(limit))).all()
        return [{"conversation_id": str(r.id), "status": r.status.value, "channel": r.channel.value,
                 "last_message_at": r.last_message_at.isoformat(),
                 "lead_temperature": r.temperature.value if r.temperature else None} for r in rows]

    async def series(self, org_id: uuid.UUID, date_from: date, date_to: date) -> list[dict]:
        """One point per day. Past days come from daily_metrics; today is computed live."""
        today = datetime.now(UTC).date()
        rows = (await self.session.execute(select(DailyMetric.day, DailyMetric.metric, DailyMetric.value).where(
            DailyMetric.organization_id == org_id, DailyMetric.day >= date_from, DailyMetric.day <= date_to,
            DailyMetric.day < today))).all()
        stored: dict[date, dict[str, float]] = {}
        for r in rows:
            stored.setdefault(r.day, {})[r.metric] = r.value
        points = []
        day = date_from
        while day <= date_to:
            if day == today:
                values = await compute_day(self.session, org_id, day)
            elif day in stored:
                values = stored[day]
            else:
                values = await compute_day(self.session, org_id, day) if day < today else {}
            points.append({"day": day.isoformat(), **{m: int(values.get(m, 0)) for m in SERIES_METRICS}})
            day += timedelta(days=1)
        return points

    async def lead_breakdown(self, org_id: uuid.UUID, date_from: date, date_to: date) -> dict:
        start, end = _bounds(date_from, date_to)
        where = (Lead.organization_id == org_id, Lead.created_at >= start, Lead.created_at < end)
        temps = (await self.session.execute(select(Lead.temperature, func.count()).where(*where)
                                            .group_by(Lead.temperature))).all()
        statuses = (await self.session.execute(select(Lead.status, func.count()).where(*where)
                                               .group_by(Lead.status))).all()
        daily = (await self.session.execute(select(cast(Lead.created_at, Date), func.count(),
                                                   func.count().filter(Lead.temperature == LeadTemperature.HOT))
                                            .where(*where).group_by(cast(Lead.created_at, Date))
                                            .order_by(cast(Lead.created_at, Date)))).all()
        return {"by_temperature": {t.value: 0 for t in LeadTemperature} | {r[0].value: r[1] for r in temps},
                "by_status": {s.value: 0 for s in LeadStatus} | {r[0].value: r[1] for r in statuses},
                "daily": [{"day": r[0].isoformat(), "leads": r[1], "hot": r[2]} for r in daily]}


