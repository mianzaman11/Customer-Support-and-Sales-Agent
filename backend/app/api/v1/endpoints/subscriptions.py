import uuid
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import func, select

from app.core.config import settings
from app.core.dependencies import DbSession, OrgContext, require
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.core.permissions import Permission
from app.core.plans import PLANS, get_plan
from app.models import Agent, Document, Membership
from app.models.enums import PlanCode
from app.schemas.common import MessageResponse
from app.schemas.subscription import (
    CheckoutRequest,
    CheckoutResponse,
    PlanOut,
    SubscriptionOut,
    TestCheckoutComplete,
    UsageOut,
)
from app.services.payments import TestPaymentProvider, get_payment_provider, sign
from app.services.plan_service import METRIC_AI_MESSAGES, METRIC_CONVERSATIONS, PlanService
from app.services.subscription_service import SubscriptionService
from app.utils.idempotency import run_idempotent

router = APIRouter(prefix="/billing", tags=["billing"])

CanRead = Annotated[OrgContext, Depends(require(Permission.BILLING_READ))]
CanManage = Annotated[OrgContext, Depends(require(Permission.BILLING_MANAGE))]


def plan_out(code: PlanCode) -> PlanOut:
    plan = get_plan(code)
    return PlanOut(code=plan.code, name=plan.name, price_usd_month=plan.price_usd_month,
                   description=plan.description, limits=asdict(plan.limits))


@router.get("/plans", response_model=list[PlanOut])
async def list_plans() -> list[PlanOut]:
    return [plan_out(code) for code in PLANS]


@router.get("/subscription", response_model=SubscriptionOut)
async def get_subscription(ctx: CanRead, db: DbSession) -> SubscriptionOut:
    sub = await SubscriptionService(db).get(ctx.organization_id)
    org = ctx.organization_id

    async def count(model) -> int:
        return (await db.execute(select(func.count()).select_from(model).where(model.organization_id == org))
                ).scalar_one()

    storage = (await db.execute(select(func.coalesce(func.sum(Document.size_bytes), 0))
                                .where(Document.organization_id == org))).scalar_one()
    plans = PlanService(db)
    usage = UsageOut(agents=await count(Agent), documents=await count(Document), storage_bytes=int(storage),
                     team_members=await count(Membership),
                     conversations_this_month=await plans.usage(org, METRIC_CONVERSATIONS),
                     ai_messages_this_month=await plans.usage(org, METRIC_AI_MESSAGES))
    return SubscriptionOut(plan=plan_out(sub.plan), status=sub.status, provider=sub.provider,
                           current_period_end=sub.current_period_end,
                           cancel_at_period_end=sub.cancel_at_period_end, usage=usage)


@router.post("/checkout", response_model=CheckoutResponse)
async def checkout(body: CheckoutRequest, ctx: CanManage, db: DbSession,
                   idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> dict:
    async def handler() -> CheckoutResponse:
        session = await SubscriptionService(db).start_checkout(ctx, body.plan, get_payment_provider())
        return CheckoutResponse(checkout_url=session.url, session_id=session.id)

    result, _ = await run_idempotent(f"checkout:{ctx.organization_id}", idempotency_key, body, handler)
    return result


@router.post("/cancel", response_model=MessageResponse)
async def cancel(ctx: CanManage, db: DbSession) -> MessageResponse:
    await SubscriptionService(db).cancel(ctx, get_payment_provider())
    return MessageResponse(message="Your subscription will end at the close of the current period.")


@router.post("/webhooks/{provider}", response_model=MessageResponse)
async def webhook(provider: str, request: Request, db: DbSession,
                  signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
                  test_signature: Annotated[str | None, Header(alias="X-Webhook-Signature")] = None) -> MessageResponse:
    """Signed events from the payment provider. Unsigned or replayed events change nothing."""
    if provider not in ("stripe", "test") or (provider == "test" and settings.payment_provider != "test"):
        raise NotFoundError("Webhook endpoint")
    payload = await request.body()
    event = get_payment_provider(provider).construct_event(payload, signature or test_signature)
    processed = await SubscriptionService(db).process_webhook(provider, event)
    return MessageResponse(message="processed" if processed else "duplicate")


@router.post("/test/complete-checkout", response_model=MessageResponse)
async def complete_test_checkout(body: TestCheckoutComplete, ctx: CanManage, db: DbSession) -> MessageResponse:
    """Test mode only: plays the payment provider by sending a signed checkout.session.completed
    webhook through the normal webhook pipeline."""
    if settings.payment_provider != "test":
        raise NotFoundError("Endpoint")
    if body.plan == PlanCode.FREE:
        raise ValidationFailedError("Choose a paid plan")
    payload = TestPaymentProvider.build_event("checkout.session.completed", {
        "id": body.session_id, "client_reference_id": str(ctx.organization_id),
        "customer": f"cus_test_{ctx.organization_id.hex[:12]}", "subscription": f"sub_test_{uuid.uuid4().hex[:16]}",
        "metadata": {"organization_id": str(ctx.organization_id), "plan": body.plan.value}})
    event = TestPaymentProvider().construct_event(payload, sign(payload, settings.test_webhook_secret))
    await SubscriptionService(db).process_webhook("test", event)
    return MessageResponse(message=f"Test payment completed. You are now on the {get_plan(body.plan).name} plan.")
