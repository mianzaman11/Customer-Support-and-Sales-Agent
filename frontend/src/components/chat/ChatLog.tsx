import { useEffect, useRef } from "react";
import type { ChatMessage } from "../../api/types";
import { formatDateTime } from "../../lib/format";

const WHO: Record<string, string> = { customer: "Customer", ai: "AI", human: "Team", system: "" };

export default function ChatLog({ messages, showSources = true, pending = false }: {
  messages: ChatMessage[]; showSources?: boolean; pending?: boolean;
}) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [messages.length, pending]);
  return (
    <div className="chat-log" aria-live="polite">
      {messages.map((m) => (
        <div key={m.id} className={`msg ${m.role}`}>
          <div className="msg-body">{m.content}</div>
          {m.role !== "system" && (
            <span className="msg-meta">
              {WHO[m.role]} · {formatDateTime(m.created_at)}
              {m.role === "ai" && typeof m.confidence === "number" && ` · confidence ${Math.round(m.confidence * 100)}%`}
            </span>
          )}
          {showSources && m.sources && m.sources.length > 0 && (
            <div className="sources">
              {m.sources.map((s) => <span key={s.index}>[{s.index}] {s.filename}</span>)}
            </div>
          )}
        </div>
      ))}
      {pending && <div className="msg ai"><div className="msg-body muted">Thinking…</div></div>}
      <div ref={end} />
    </div>
  );
}
