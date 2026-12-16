"""Plans, checkout and webhook processing."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import OrgContext
from app.core.exceptions import AppError, ValidationFailedError
from app.core.logging import get_logger
from app.models import Subscription, WebhookEvent
from app.models.enums import PlanCode, SubscriptionStatus
from app.services.payments import CheckoutSession, PaymentProvider, ProviderEvent

logger = get_logger(__name__)

STATUS_MAP = {"active": SubscriptionStatus.ACTIVE, "trialing": SubscriptionStatus.TRIALING,
              "past_due": SubscriptionStatus.PAST_DUE, "unpaid": SubscriptionStatus.PAST_DUE,
              "canceled": SubscriptionStatus.CANCELED, "incomplete_expired": SubscriptionStatus.CANCELED}


def _ts(value: object) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if isinstance(value, int | float) else None


class SubscriptionService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, org_id: uuid.UUID) -> Subscription:
        sub = (await self.session.execute(
            select(Subscription).where(Subscription.organization_id == org_id))).scalar_one_or_none()
        if sub is None:  # organizations created before billing existed
            sub = Subscription(organization_id=org_id, plan=PlanCode.FREE, status=SubscriptionStatus.ACTIVE,
                               provider="none")
            self.session.add(sub)
            await self.session.commit()
        return sub

    async def start_checkout(self, ctx: OrgContext, plan: PlanCode, provider: PaymentProvider) -> CheckoutSession:
        if plan == PlanCode.FREE:
            raise ValidationFailedError("The free plan needs no checkout. Cancel your subscription instead.")
        current = await self.get(ctx.organization_id)
        if current.plan == plan and current.status == SubscriptionStatus.ACTIVE:
            raise ValidationFailedError("You are already on this plan", code="already_on_plan")
        return await provider.create_checkout(
            organization_id=ctx.organization_id, plan=plan, customer_email=ctx.user.email,
            success_url=f"{settings.frontend_url}/app/billing?checkout=success",
            cancel_url=f"{settings.frontend_url}/app/billing?checkout=cancelled")

    async def cancel(self, ctx: OrgContext, provider: PaymentProvider) -> Subscription:
        sub = await self.get(ctx.organization_id)
        if sub.plan == PlanCode.FREE:
            raise AppError("You are on the free plan", code="nothing_to_cancel")
        if sub.provider_subscription_id:
            await provider.cancel_subscription(sub.provider_subscription_id)
        sub.cancel_at_period_end = True
        await self.session.commit()
        return sub

    async def process_webhook(self, provider_name: str, event: ProviderEvent) -> bool:
        """Applies an event exactly once. Returns False for duplicates.

        The event row is inserted in the same transaction as the subscription change. A concurrent
        delivery of the same event waits on the unique index and then sees the conflict."""
        stmt = (insert(WebhookEvent)
                .values(provider=provider_name, event_id=event.id, event_type=event.type, payload=event.raw)
                .on_conflict_do_nothing(index_elements=["provider", "event_id"]).returning(WebhookEvent.id))
        try:
            row_id = (await self.session.execute(stmt)).scalar_one_or_none()
            if row_id is None:
                await self.session.rollback()
                logger.info("duplicate webhook ignored", extra={"event_type": event.type})
                return False
            await self._apply(provider_name, event)
            webhook = await self.session.get(WebhookEvent, row_id)
            webhook.processed_at = datetime.now(UTC)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        logger.info("webhook processed", extra={"event_type": event.type})
        return True

    async def _sub_for(self, org_id: str | None, provider_sub_id: str | None) -> Subscription | None:
        if org_id:
            try:
                return (await self.session.execute(select(Subscription).where(
                    Subscription.organization_id == uuid.UUID(org_id)).with_for_update())).scalar_one_or_none()
            except ValueError:
                return None
        if provider_sub_id:
            return (await self.session.execute(select(Subscription).where(
                Subscription.provider_subscription_id == provider_sub_id).with_for_update())).scalar_one_or_none()
        return None

    async def _apply(self, provider_name: str, event: ProviderEvent) -> None:
        obj = event.data
        meta = obj.get("metadata") or {}
        if event.type == "checkout.session.completed":
            sub = await self._sub_for(meta.get("organization_id") or obj.get("client_reference_id"), None)
            if sub is None:
                return
            sub.plan = PlanCode(meta["plan"])
            sub.status = SubscriptionStatus.ACTIVE
            sub.provider = provider_name
            sub.provider_customer_id = obj.get("customer")
            sub.provider_subscription_id = obj.get("subscription")
            sub.cancel_at_period_end = False
        elif event.type in ("customer.subscription.updated", "customer.subscription.created"):
            sub = await self._sub_for(meta.get("organization_id"), obj.get("id"))
            if sub is None:
                return
            if meta.get("plan"):
                sub.plan = PlanCode(meta["plan"])
            sub.status = STATUS_MAP.get(obj.get("status", ""), sub.status)
            sub.provider_subscription_id = obj.get("id") or sub.provider_subscription_id
            sub.current_period_start = _ts(obj.get("current_period_start")) or sub.current_period_start
            sub.current_period_end = _ts(obj.get("current_period_end")) or sub.current_period_end
            sub.cancel_at_period_end = bool(obj.get("cancel_at_period_end", sub.cancel_at_period_end))
        elif event.type == "customer.subscription.deleted":
            sub = await self._sub_for(meta.get("organization_id"), obj.get("id"))
            if sub is None:
                return
            sub.plan = PlanCode.FREE
            sub.status = SubscriptionStatus.ACTIVE
            sub.provider_subscription_id = None
            sub.cancel_at_period_end = False
        elif event.type == "invoice.payment_failed":
            sub = await self._sub_for(None, obj.get("subscription"))
            if sub is not None:
                sub.status = SubscriptionStatus.PAST_DUE
