import { describe, expect, it } from "vitest";
import { formatBytes, humanize, percent } from "./format";
import { planFeatures } from "./plans";

describe("format helpers", () => {
  it("formats sizes, ratios and enum values", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(3 * 1024 * 1024)).toBe("3.0 MB");
    expect(percent(0.256)).toBe("26%");
    expect(humanize("pending_handoff")).toBe("Pending handoff");
  });

  it("describes plan limits, including unlimited ones", () => {
    const features = planFeatures({ agents: 1, monthly_conversations: 100, documents: 10, storage_mb: 50, team_members: null, monthly_ai_messages: 500 });
    expect(features).toContain("1 agent");
    expect(features).toContain("Unlimited team members");
    expect(features).toContain("50 MB storage");
  });
});
