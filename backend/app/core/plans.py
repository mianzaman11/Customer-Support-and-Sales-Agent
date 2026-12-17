"""Plan catalogue and limits. `None` means unlimited."""

from dataclasses import dataclass

from app.models.enums import PlanCode


@dataclass(frozen=True)
class PlanLimits:
    agents: int | None
    monthly_conversations: int | None
    documents: int | None
    storage_mb: int | None
    team_members: int | None
    monthly_ai_messages: int | None


@dataclass(frozen=True)
class Plan:
    code: PlanCode
    name: str
    price_usd_month: int
    description: str
    limits: PlanLimits


PLANS: dict[PlanCode, Plan] = {
    PlanCode.FREE: Plan(PlanCode.FREE, "Free", 0, "Try the agent on one site.",
                        PlanLimits(1, 100, 10, 25, 2, 300)),
    PlanCode.STARTER: Plan(PlanCode.STARTER, "Starter", 29, "For small teams getting started.",
                           PlanLimits(3, 1_000, 50, 250, 5, 3_000)),
    PlanCode.PROFESSIONAL: Plan(PlanCode.PROFESSIONAL, "Professional", 99, "For growing support and sales teams.",
                                PlanLimits(10, 10_000, 500, 2_000, 20, 30_000)),
    PlanCode.BUSINESS: Plan(PlanCode.BUSINESS, "Business", 299, "High volume, many agents, priority support.",
                            PlanLimits(None, 100_000, None, 20_000, None, 300_000)),
}


def get_plan(code: PlanCode | str) -> Plan:
    return PLANS[PlanCode(code)]
