/**
 * Embeddable chat widget.
 *   <script src="https://app.example.com/widget.js" data-agent-key="pk_..." data-api-url="https://app.example.com" defer></script>
 * Renders inside a shadow root so the host page's CSS cannot break it and it cannot break the page.
 * Never sees dashboard credentials or the LLM key: it only talks to /api/v1/public with a visitor token.
 */
import { WidgetApi, WidgetError, type PublicMessage } from "./api";
import { WIDGET_CSS } from "./styles";

const HUMAN_STATES = new Set(["pending_handoff", "human_active"]);
const POLL_MS = 4000;

function el<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Record<string, string> = {}, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text; // textContent only: message text is never parsed as HTML
  return node;
}

export async function mountWidget(agentKey: string, apiUrl: string): Promise<void> {
  const api = new WidgetApi(apiUrl, agentKey);
  let config;
  try {
    config = await api.config();
  } catch (e) {
    console.warn("[support-widget] disabled:", e instanceof Error ? e.message : e);
    return;
  }

  const host = el("div", { id: "support-agent-widget" });
  const root = host.attachShadow({ mode: "open" });
  root.appendChild(el("style", {}, WIDGET_CSS));

  const launcher = el("button", { class: "launcher", "aria-expanded": "false", "aria-controls": "sa-panel" }, "Chat with us");
  const panel = el("section", { class: "panel", id: "sa-panel", role: "dialog", "aria-label": `Chat with ${config.business_name}` });
  panel.hidden = true;

  const header = el("header");
  const title = el("div");
  title.append(el("strong", {}, config.business_name), el("span", {}, config.name));
  const close = el("button", { class: "icon", "aria-label": "Close chat" });
  header.append(title, close);

  const log = el("div", { class: "log", "aria-live": "polite" });
  const form = el("form");
  const input = el("textarea", { "aria-label": "Your message", placeholder: "Type your message", maxlength: "4000", rows: "1" });
  const send = el("button", { class: "send", type: "submit" }, "Send");
  form.append(input, send);
  const footer = el("div", { class: "footer" });
  const human = el("button", { class: "link", type: "button" }, "Talk to a person");
  const restart = el("button", { class: "link", type: "button" }, "New conversation");
  footer.append(human, restart);
  panel.append(header, log, form, footer);
  root.append(launcher, panel);
  document.body.appendChild(host);

  let status = "open";
  let busy = false;
  let pollTimer: number | undefined;
  const shown = new Set<string>();

  const who = (role: PublicMessage["role"]) => (role === "customer" ? "You" : role === "human" ? "Team" : config.name);
  const notice = (text: string) => { log.appendChild(el("div", { class: "notice" }, text)); log.scrollTop = log.scrollHeight; };
  const render = (m: PublicMessage) => {
    if (shown.has(m.id) || m.role === "system") return;
    shown.add(m.id);
    log.append(el("div", { class: `who ${m.role}` }, who(m.role)), el("div", { class: `msg ${m.role}` }, m.content));
    log.scrollTop = log.scrollHeight;
  };
  const reset = () => {
    log.textContent = "";
    shown.clear();
    log.appendChild(el("div", { class: "msg ai" }, config.welcome_message));
    status = "open";
  };

  const sync = async () => {
    const id = api.stored.conversationId;
    if (!id) return;
    try {
      (await api.messages(id)).forEach(render);
    } catch (e) {
      if (e instanceof WidgetError && e.status === 404) { api.forgetConversation(); reset(); }
    }
  };

  const schedulePoll = () => {
    window.clearInterval(pollTimer);
    if (!panel.hidden && api.stored.conversationId && HUMAN_STATES.has(status)) {
      pollTimer = window.setInterval(() => void sync(), POLL_MS);
    }
  };

  const submit = async () => {
    const content = input.value.trim();
    if (!content || busy) return;
    busy = true;
    send.disabled = true;
    input.value = "";
    const typing = el("div", { class: "msg ai typing" }, "...");
    log.appendChild(typing);
    log.scrollTop = log.scrollHeight;
    try {
      const res = await api.send(content);
      typing.remove();
      render(res.customer_message);
      if (res.reply) render(res.reply);
      status = res.status;
      if (res.handoff) notice("A member of our team will reply here shortly.");
    } catch (e) {
      typing.remove();
      input.value = content;
      notice(e instanceof Error ? e.message : "Message not sent. Please try again.");
    } finally {
      busy = false;
      send.disabled = false;
      schedulePoll();
      input.focus();
    }
  };

  const toggle = (open: boolean) => {
    panel.hidden = !open;
    launcher.setAttribute("aria-expanded", String(open));
    launcher.textContent = open ? "Close chat" : "Chat with us";
    if (open) { void sync(); input.focus(); }
    schedulePoll();
  };

  launcher.addEventListener("click", () => toggle(launcher.getAttribute("aria-expanded") !== "true"));
  close.addEventListener("click", () => toggle(false));
  form.addEventListener("submit", (e) => { e.preventDefault(); void submit(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void submit(); }
    if (e.key === "Escape") toggle(false);
  });
  human.addEventListener("click", async () => {
    const id = api.stored.conversationId;
    if (!id) { notice("Send a message first, then we can bring in a person."); return; }
    try {
      notice((await api.requestHuman(id)).message);
      status = "pending_handoff";
      schedulePoll();
    } catch (e) { notice(e instanceof Error ? e.message : "Could not reach the team."); }
  });
  restart.addEventListener("click", () => { api.forgetConversation(); reset(); schedulePoll(); });

  reset();
}

function boot(): void {
  const script = (document.currentScript as HTMLScriptElement | null)
    ?? document.querySelector<HTMLScriptElement>("script[data-agent-key]");
  const key = script?.dataset.agentKey;
  if (!key) { console.warn("[support-widget] missing data-agent-key"); return; }
  const apiUrl = script?.dataset.apiUrl || new URL(script!.src).origin;
  const start = () => void mountWidget(key, apiUrl);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
}

boot();
