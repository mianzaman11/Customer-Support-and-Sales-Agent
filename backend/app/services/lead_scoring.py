"""Explainable, rule-based lead scoring.

The LLM only extracts facts the customer stated. The score is computed here from those facts with
the agent's configured weights, so every point can be traced to a signal ("budget stated: +15").
"""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import LeadTemperature
from app.schemas.agent import LeadSettings

Level = Literal["none", "low", "medium", "high"]
LEVEL_FACTOR = {"none": 0.0, "low": 0.3, "medium": 0.6, "high": 1.0}


class LeadSignals(BaseModel):
    """Facts extracted from the customer's own messages. Unknown means null, never a guess."""

    purchase_intent: Level = "none"
    product_interest: str | None = Field(default=None, max_length=255)
    budget: str | None = Field(default=None, max_length=120)
    quantity: str | None = Field(default=None, max_length=120)
    urgency: Level = "none"
    requirements: list[str] = Field(default_factory=list, max_length=10)
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=200)


@dataclass
class ScoreResult:
    score: int
    temperature: LeadTemperature
    breakdown: list[dict]

    @property
    def is_lead(self) -> bool:
        return self.score > 0


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def verify_signals(signals: LeadSignals, customer_text: str) -> LeadSignals:
    """Drop anything the customer did not actually write. Protects against invented contact data."""
    text = customer_text.lower()
    digits_text = _digits(customer_text)
    data = signals.model_dump()
    if signals.email and signals.email.lower() not in text:
        data["email"] = None
    if signals.phone and (len(_digits(signals.phone)) < 7 or _digits(signals.phone) not in digits_text):
        data["phone"] = None
    for field in ("name", "company"):
        value = data.get(field)
        if value and value.lower() not in text:
            data[field] = None
    for field in ("budget", "quantity"):
        value = data.get(field)
        if not value:
            continue
        numbers = re.findall(r"\d+", value)
        stated = value.lower() in text or (numbers and all(n in digits_text for n in numbers))
        if not stated:
            data[field] = None
    # Deterministic extraction backs up the model for contact details.
    if not data["email"]:
        found = _EMAIL.findall(customer_text)
        data["email"] = found[-1] if found else None
    if not data["phone"]:
        found = [p for p in _PHONE.findall(customer_text) if 7 <= len(_digits(p)) <= 15]
        data["phone"] = found[-1].strip() if found else None
    return LeadSignals.model_validate(data)


def score_signals(signals: LeadSignals, settings: LeadSettings) -> ScoreResult:
    w = settings.weights
    breakdown: list[dict] = []

    def add(signal: str, points: float, detail: str) -> None:
        if points > 0:
            breakdown.append({"signal": signal, "points": round(points), "detail": detail})

    add("purchase_intent", w.purchase_intent * LEVEL_FACTOR[signals.purchase_intent],
        f"Purchase intent: {signals.purchase_intent}")
    add("urgency", w.urgency * LEVEL_FACTOR[signals.urgency], f"Urgency: {signals.urgency}")
    if signals.product_interest:
        add("product_interest", w.product_interest, f"Interested in: {signals.product_interest}")
    if signals.budget:
        add("budget", w.budget, f"Budget stated: {signals.budget}")
    if signals.quantity:
        add("quantity", w.quantity, f"Quantity: {signals.quantity}")
    if signals.requirements:
        add("requirements", w.requirements, f"{len(signals.requirements)} requirement(s) described")
    if signals.email:
        add("email", w.email, "Email shared")
    if signals.phone:
        add("phone", w.phone, "Phone shared")

    score = min(100, sum(item["points"] for item in breakdown))
    if score >= settings.hot_threshold:
        temperature = LeadTemperature.HOT
    elif score >= settings.warm_threshold:
        temperature = LeadTemperature.WARM
    else:
        temperature = LeadTemperature.COLD
    return ScoreResult(score, temperature, breakdown)
