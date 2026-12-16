import { beforeEach, describe, expect, it, vi } from "vitest";
import { WidgetApi } from "./api";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const future = () => new Date(Date.now() + 3600_000).toISOString();

describe("widget api", () => {
  beforeEach(() => localStorage.clear());

  it("creates a visitor session once and reuses the token", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(json(200, { visitor_token: "t1", visitor_id: "visitor_123", expires_at: future() }))
      .mockResolvedValueOnce(json(200, { conversation_id: "c1", status: "open", customer_message: {}, reply: null, handoff: false }))
      .mockResolvedValueOnce(json(200, []));
    vi.stubGlobal("fetch", fetchMock);
    const api = new WidgetApi("https://app.example.com/", "pk_abc");

    await api.send("hello");
    await api.messages("c1");

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(fetchMock.mock.calls[0][0]).toBe("https://app.example.com/api/v1/public/agents/pk_abc/sessions");
    const sendInit = fetchMock.mock.calls[1][1] as RequestInit;
    expect(new Headers(sendInit.headers).get("X-Visitor-Token")).toBe("t1");
    expect(new Headers(sendInit.headers).get("Idempotency-Key")).toBeTruthy();
    expect(sendInit.credentials).toBe("omit");
    expect(api.stored.conversationId).toBe("c1");
  });

  it("gets a fresh token once when the old one is rejected", async () => {
    localStorage.setItem("sa_widget_pk_abc", JSON.stringify({ token: "old", tokenExpires: future(), visitorId: "visitor_123" }));
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(json(401, { error: { code: "invalid_visitor_token", message: "expired" } }))
      .mockResolvedValueOnce(json(200, { visitor_token: "new", visitor_id: "visitor_123", expires_at: future() }))
      .mockResolvedValueOnce(json(200, []));
    vi.stubGlobal("fetch", fetchMock);

    await expect(new WidgetApi("https://x.test", "pk_abc").messages("c1")).resolves.toEqual([]);
    const sessionBody = JSON.parse((fetchMock.mock.calls[1][1] as RequestInit).body as string);
    expect(sessionBody.visitor_id).toBe("visitor_123");
    expect(new Headers((fetchMock.mock.calls[2][1] as RequestInit).headers).get("X-Visitor-Token")).toBe("new");
  });

  it("surfaces the server's error message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(403, { error: { code: "origin_not_allowed", message: "This website is not allowed" } })));
    await expect(new WidgetApi("https://x.test", "pk_abc").config()).rejects.toMatchObject({ status: 403, code: "origin_not_allowed" });
  });
});
