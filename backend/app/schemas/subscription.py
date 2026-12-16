from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import PlanCode, SubscriptionStatus


class PlanLimitsOut(BaseModel):
    agents: int | None
    monthly_conversations: int | None
    documents: int | None
    storage_mb: int | None
    team_members: int | None
    monthly_ai_messages: int | None


class PlanOut(BaseModel):
    code: PlanCode
    name: str
    price_usd_month: int
    description: str
    limits: PlanLimitsOut


class UsageOut(BaseModel):
    agents: int
    documents: int
    storage_bytes: int
    team_members: int
    conversations_this_month: int
    ai_messages_this_month: int


class SubscriptionOut(BaseModel):
    plan: PlanOut
    status: SubscriptionStatus
    provider: str
    current_period_end: datetime | None
    cancel_at_period_end: bool
    usage: UsageOut


class CheckoutRequest(BaseModel):
    plan: PlanCode


class CheckoutResponse(BaseModel):
    checkout_url: str
    session_id: str


class TestCheckoutComplete(BaseModel):
    session_id: str = Field(min_length=5, max_length=100)
    plan: PlanCode
