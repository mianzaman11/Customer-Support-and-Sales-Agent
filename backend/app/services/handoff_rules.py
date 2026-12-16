"""Rules that decide when a conversation should move from the AI to a human."""

import re
from dataclasses import dataclass

from app.schemas.agent import HandoffSettings

_HUMAN_REQUEST = re.compile(
    r"\b(human|real person|live (agent|person|chat)|talk to (someone|a person|an agent|support|sales)|"
    r"speak (to|with) (someone|a person|an agent|a human|support|sales)|customer (service|care) (agent|rep)|"
    r"representative|operator|insaan|banda)\b", re.IGNORECASE)


@dataclass(frozen=True)
class HandoffDecision:
    handoff: bool
    reason: str | None = None


def check_customer_message(text: str, settings: HandoffSettings) -> HandoffDecision:
    if not settings.enabled:
        return HandoffDecision(False)
    if settings.on_customer_request and _HUMAN_REQUEST.search(text):
        return HandoffDecision(True, "Customer asked for a human")
    lowered = text.lower()
    for keyword in settings.keywords:
        if keyword and keyword.lower() in lowered:
            return HandoffDecision(True, f"Matched escalation keyword: {keyword}")
    return HandoffDecision(False)


def check_ai_answer(confidence: float, recent_ai_confidences: list[float], settings: HandoffSettings
                    ) -> HandoffDecision:
    """Escalate after `max_unanswered_turns` consecutive low-confidence answers (including this one)."""
    if not settings.enabled:
        return HandoffDecision(False)
    if confidence >= settings.min_confidence:
        return HandoffDecision(False)
    streak = 1
    for previous in reversed(recent_ai_confidences):
        if previous >= settings.min_confidence:
            break
        streak += 1
    if streak >= settings.max_unanswered_turns:
        return HandoffDecision(True, "The AI could not answer confidently")
    return HandoffDecision(False)
