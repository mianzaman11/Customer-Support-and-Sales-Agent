import { useState, type FormEvent } from "react";
import { errorMessage } from "../../api/client";
import { chatApi } from "../../api/endpoints";
import type { ChatMessage } from "../../api/types";
import ChatLog from "../../components/chat/ChatLog";
import { useAuth } from "../../context/AuthContext";

/** Talks to the agent through the authenticated dashboard endpoint, so tests count as real conversations. */
export default function TestChat({ agentId, welcome }: { agentId: string; welcome: string }) {
  const { can } = useAuth();
  const greeting: ChatMessage = { id: "welcome", role: "ai", content: welcome, created_at: new Date().toISOString() };
  const [messages, setMessages] = useState<ChatMessage[]>([greeting]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    const content = text.trim();
    if (!content || busy) return;
    setBusy(true);
    setNotice(null);
    setText("");
    try {
      const res = await chatApi.send(agentId, content, conversationId);
      setConversationId(res.conversation_id);
      setMessages((m) => [...m, res.customer_message, ...(res.reply ? [res.reply] : [])]);
      if (res.handoff) setNotice("This conversation was handed to a human. Find it under Conversations.");
    } catch (err) {
      setText(content);
      setNotice(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (!can("support_agent")) return <p className="muted">Viewers cannot send test messages.</p>;

  return (
    <div className="stack-sm">
      <div className="chat" style={{ height: 420 }}>
        <ChatLog messages={messages} pending={busy} />
        <form className="chat-input" onSubmit={send}>
          <input className="input" aria-label="Message" placeholder="Ask something a customer would ask" value={text}
                 maxLength={4000} onChange={(e) => setText(e.target.value)} />
          <button className="btn btn-primary" disabled={busy || !text.trim()}>Send</button>
        </form>
      </div>
      {notice && <p className="muted" role="status">{notice}</p>}
      <button className="btn btn-sm btn-ghost" onClick={() => { setMessages([greeting]); setConversationId(null); setNotice(null); }}>
        Start over
      </button>
    </div>
  );
}
