import type { PlanLimits } from "../api/types";

const fmt = (n: number | null, unit: string) => (n === null ? `Unlimited ${unit}` : `${n.toLocaleString()} ${unit}`);

export function planFeatures(l: PlanLimits): string[] {
  return [
    fmt(l.agents, l.agents === 1 ? "agent" : "agents"),
    fmt(l.monthly_conversations, "conversations / month"),
    fmt(l.monthly_ai_messages, "AI replies / month"),
    fmt(l.documents, "documents"),
    l.storage_mb === null ? "Unlimited storage" : `${l.storage_mb} MB storage`,
    fmt(l.team_members, l.team_members === 1 ? "team member" : "team members"),
  ];
}
