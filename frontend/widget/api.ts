/** Minimal client for the public widget API. No cookies: a short-lived visitor token identifies the chat. */

export interface PublicConfig { public_key: string; name: string; business_name: string; welcome_message: string }
export interface PublicMessage { id: string; role: "customer" | "ai" | "human" | "system"; content: string; created_at: string }
export interface PublicChatResponse {
  conversation_id: string; status: string; customer_message: PublicMessage; reply: PublicMessage | null; handoff: boolean;
}

interface Stored { visitorId?: string; token?: string; tokenExpires?: string; conversationId?: string }

export class WidgetError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) { super(message); }
}

export class WidgetApi {
  private readonly base: string;
  private readonly storageKey: string;

  constructor(apiUrl: string, private readonly agentKey: string) {
    this.base = `${apiUrl.replace(/\/+$/, "")}/api/v1/public`;
    this.storageKey = `sa_widget_${agentKey}`;
  }

  get stored(): Stored {
    try { return JSON.parse(localStorage.getItem(this.storageKey) ?? "{}") as Stored; } catch { return {}; }
  }

  save(patch: Partial<Stored>): void {
    try { localStorage.setItem(this.storageKey, JSON.stringify({ ...this.stored, ...patch })); } catch { /* storage blocked */ }
  }

  forgetConversation(): void {
    this.save({ conversationId: undefined });
  }

  private async request<T>(path: string, init: RequestInit = {}, auth = true, retry = true): Promise<T> {
    const headers = new Headers(init.headers);
    if (init.body) headers.set("Content-Type", "application/json");
    if (auth) headers.set("X-Visitor-Token", await this.token());
    const resp = await fetch(`${this.base}${path}`, { ...init, headers, credentials: "omit" });
    if (resp.status === 401 && auth && retry) {
      this.save({ token: undefined });
      return this.request<T>(path, init, auth, false);
    }
    if (!resp.ok) {
      let message = "Something went wrong. Please try again.";
      let code: string | undefined;
      try {
        const body = await resp.json() as { error?: { message?: string; code?: string } };
        message = body.error?.message ?? message;
        code = body.error?.code;
      } catch { /* not JSON */ }
      throw new WidgetError(message, resp.status, code);
    }
    return resp.json() as Promise<T>;
  }

  private async token(): Promise<string> {
    const s = this.stored;
    if (s.token && s.tokenExpires && new Date(s.tokenExpires).getTime() - Date.now() > 60_000) return s.token;
    const session = await this.request<{ visitor_token: string; visitor_id: string; expires_at: string }>(
      `/agents/${encodeURIComponent(this.agentKey)}/sessions`,
      { method: "POST", body: JSON.stringify({ visitor_id: s.visitorId ?? null }) }, false);
    this.save({ token: session.visitor_token, tokenExpires: session.expires_at, visitorId: session.visitor_id });
    return session.visitor_token;
  }

  config(): Promise<PublicConfig> {
    return this.request(`/agents/${encodeURIComponent(this.agentKey)}`, {}, false);
  }

  async send(content: string): Promise<PublicChatResponse> {
    const key = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
    const res = await this.request<PublicChatResponse>("/chat/messages", {
      method: "POST", headers: { "Idempotency-Key": key },
      body: JSON.stringify({ content, conversation_id: this.stored.conversationId ?? null }),
    });
    this.save({ conversationId: res.conversation_id });
    return res;
  }

  messages(conversationId: string): Promise<PublicMessage[]> {
    return this.request(`/chat/conversations/${conversationId}/messages`);
  }

  requestHuman(conversationId: string): Promise<{ message: string }> {
    return this.request(`/chat/conversations/${conversationId}/handoff`, { method: "POST" });
  }
}
