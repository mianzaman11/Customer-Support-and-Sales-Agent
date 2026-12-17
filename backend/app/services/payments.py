"""Payment providers behind one interface.

A subscription only changes when a signed webhook arrives; the browser returning from checkout
proves nothing. Both providers sign webhooks the same way (HMAC-SHA256 of "<timestamp>.<body>",
header "t=<timestamp>,v1=<hex>"), which is Stripe's scheme, so one verifier serves both.
"""

import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import settings
from app.core.exceptions import AppError, AuthenticationError, ExternalServiceError
from app.models.enums import PlanCode


@dataclass
class CheckoutSession:
    id: str
    url: str


@dataclass
class ProviderEvent:
    id: str
    type: str
    data: dict[str, Any]
    raw: dict[str, Any]


def sign(payload: bytes, secret: str, timestamp: int | None = None) -> str:
    ts = timestamp or int(time.time())
    digest = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


def verify_signature(payload: bytes, header: str | None, secret: str) -> None:
    if not header:
        raise AuthenticationError("Missing webhook signature", code="invalid_signature")
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    try:
        ts = int(parts.get("t", ""))
    except ValueError as exc:
        raise AuthenticationError("Malformed webhook signature", code="invalid_signature") from exc
    if abs(time.time() - ts) > settings.webhook_tolerance_seconds:
        raise AuthenticationError("Webhook timestamp outside tolerance", code="invalid_signature")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    signatures = [v for k, v in (p.split("=", 1) for p in header.split(",") if "=" in p) if k == "v1"]
    if not any(hmac.compare_digest(expected, s) for s in signatures):
        raise AuthenticationError("Invalid webhook signature", code="invalid_signature")


def parse_event(payload: bytes) -> ProviderEvent:
    try:
        body = json.loads(payload)
        return ProviderEvent(id=str(body["id"]), type=str(body["type"]), data=body["data"]["object"], raw=body)
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError("Malformed webhook payload", code="invalid_payload") from exc


class PaymentProvider(Protocol):
    name: str

    async def create_checkout(self, *, organization_id: uuid.UUID, plan: PlanCode, customer_email: str,
                              success_url: str, cancel_url: str) -> CheckoutSession: ...

    async def cancel_subscription(self, provider_subscription_id: str) -> None: ...

    def construct_event(self, payload: bytes, signature: str | None) -> ProviderEvent: ...


class TestPaymentProvider:
    """No real money. Checkout opens a page in the dashboard that completes the purchase by
    producing a signed webhook, which goes through the exact same processing as Stripe's."""

    name = "test"

    async def create_checkout(self, *, organization_id: uuid.UUID, plan: PlanCode, customer_email: str,
                              success_url: str, cancel_url: str) -> CheckoutSession:
        session_id = f"cs_test_{uuid.uuid4().hex}"
        return CheckoutSession(session_id, f"{settings.frontend_url}/app/billing/test-checkout?session={session_id}"
                                           f"&plan={plan.value}")

    async def cancel_subscription(self, provider_subscription_id: str) -> None:
        return None

    def construct_event(self, payload: bytes, signature: str | None) -> ProviderEvent:
        verify_signature(payload, signature, settings.test_webhook_secret)
        return parse_event(payload)

    @staticmethod
    def build_event(event_type: str, obj: dict[str, Any]) -> bytes:
        return json.dumps({"id": f"evt_test_{uuid.uuid4().hex}", "type": event_type, "data": {"object": obj}}).encode()


class StripePaymentProvider:
    name = "stripe"
    api = "https://api.stripe.com/v1"

    def __init__(self) -> None:
        if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
            raise AppError("Stripe is not configured", code="payments_not_configured")
        self.prices = {PlanCode.STARTER: settings.stripe_price_starter,
                       PlanCode.PROFESSIONAL: settings.stripe_price_professional,
                       PlanCode.BUSINESS: settings.stripe_price_business}

    async def _post(self, path: str, data: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(f"{self.api}{path}", data=data, auth=(settings.stripe_secret_key or "", ""))
        if resp.status_code >= 400:
            raise ExternalServiceError("The payment provider returned an error", code="payment_provider_error")
        return resp.json()

    async def create_checkout(self, *, organization_id: uuid.UUID, plan: PlanCode, customer_email: str,
                              success_url: str, cancel_url: str) -> CheckoutSession:
        price = self.prices.get(plan)
        if not price:
            raise AppError(f"No Stripe price configured for {plan.value}", code="payments_not_configured")
        body = await self._post("/checkout/sessions", {
            "mode": "subscription", "line_items[0][price]": price, "line_items[0][quantity]": 1,
            "customer_email": customer_email, "success_url": success_url, "cancel_url": cancel_url,
            "client_reference_id": str(organization_id),
            "metadata[organization_id]": str(organization_id), "metadata[plan]": plan.value,
            "subscription_data[metadata][organization_id]": str(organization_id),
            "subscription_data[metadata][plan]": plan.value})
        return CheckoutSession(body["id"], body["url"])

    async def cancel_subscription(self, provider_subscription_id: str) -> None:
        await self._post(f"/subscriptions/{provider_subscription_id}", {"cancel_at_period_end": "true"})

    def construct_event(self, payload: bytes, signature: str | None) -> ProviderEvent:
        verify_signature(payload, signature, settings.stripe_webhook_secret or "")
        return parse_event(payload)


def get_payment_provider(name: str | None = None) -> PaymentProvider:
    name = name or settings.payment_provider
    if name == "stripe":
        return StripePaymentProvider()
    if name == "test":
        return TestPaymentProvider()
    raise AppError("Unknown payment provider", code="unknown_provider")
