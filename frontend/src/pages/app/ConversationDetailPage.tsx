import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { conversationApi, orgApi } from "../../api/endpoints";
import ChatLog from "../../components/chat/ChatLog";
import { Badge, Card, ErrorState, LoadingBlock, PageHeader } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync, useInterval } from "../../hooks/useAsync";
import { formatDateTime, humanize } from "../../lib/format";

export default function ConversationDetailPage() {
  const { id } = useParams();
  const { user, currentOrg, can } = useAuth();
  const canHandle = can("support_agent");
  const toast = useToast();
  const conv = useAsync(() => conversationApi.get(id!), [id]);
  const notes = useAsync(() => conversationApi.notes(id!), [id]);
  const members = useAsync(() => orgApi.members(currentOrg!.organization_id), [currentOrg?.organization_id]);
  const [reply, setReply] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const live = conv.data && ["open", "pending_handoff", "human_active"].includes(conv.data.status);
  useInterval(() => void conv.reload(), 5000, !!live);

  const run = async (fn: () => Promise<unknown>, done?: string) => {
    setBusy(true);
    try { await fn(); if (done) toast(done, "success"); await conv.reload(); } catch (e) { toast(errorMessage(e), "error"); } finally { setBusy(false); }
  };

  const sendReply = (e: FormEvent) => {
    e.preventDefault();
    const content = reply.trim();
    if (!content) return;
    void run(async () => { await conversationApi.reply(id!, content); setReply(""); });
  };

  const addNote = async (e: FormEvent) => {
    e.preventDefault();
    if (!note.trim()) return;
    try { await conversationApi.addNote(id!, note.trim()); setNote(""); void notes.reload(); } catch (err) { toast(errorMessage(err), "error"); }
  };

  if (conv.loading && !conv.data) return <LoadingBlock />;
  if (conv.error) return <ErrorState message={conv.error} onRetry={conv.reload} />;
  const c = conv.data!;
  const assignee = members.data?.find((m) => m.user_id === c.assigned_user_id);
  const humanMode = c.status === "human_active";

  return (
    <>
      <PageHeader eyebrow="Inbox / Conversations" title="Conversation" description={`Started ${formatDateTime(c.created_at)} · ${humanize(c.channel)}`}
                  actions={<Link to="/app/conversations" className="btn btn-ghost">Back</Link>} />
      <div className="split">
        <div className="stack">
          <div className="chat">
            <ChatLog messages={c.messages} />
            {canHandle && live && (
              humanMode ? (
                <form className="chat-input" onSubmit={sendReply}>
                  <input className="input" aria-label="Reply" placeholder="Write a reply to the customer" value={reply}
                         maxLength={4000} onChange={(e) => setReply(e.target.value)} />
                  <button className="btn btn-primary" disabled={busy || !reply.trim()}>Send</button>
                </form>
              ) : (
                <div className="chat-input row-between">
                  <span className="muted">{c.ai_enabled ? "The AI is answering this conversation." : "Waiting for a team member."}</span>
                  <button className="btn btn-primary" disabled={busy} onClick={() => run(() => conversationApi.action(c.id, "take-over"), "You are now handling this conversation.")}>Take over</button>
                </div>
              )
            )}
          </div>
        </div>
        <div className="stack">
          <Card title="Details">
            <dl className="kv">
              <dt>Status</dt><dd><Badge value={c.status} /></dd>
              <dt>AI replies</dt><dd>{c.ai_enabled ? "On" : "Off"}</dd>
              <dt>Lead</dt><dd>{c.lead_temperature ? <Badge value={c.lead_temperature} /> : "—"}</dd>
              <dt>Assigned to</dt><dd>{assignee ? assignee.full_name : "Nobody"}</dd>
              {c.handoff_reason && <><dt>Handoff reason</dt><dd>{c.handoff_reason}</dd></>}
              <dt>Messages</dt><dd>{c.message_count}</dd>
            </dl>
          </Card>
          {canHandle && (
            <Card title="Actions">
              <div className="stack-sm">
                {c.status === "open" && <button className="btn" disabled={busy} onClick={() => run(() => conversationApi.handoff(c.id, "Escalated from dashboard"), "Marked as waiting for a human.")}>Hand off to a human</button>}
                {humanMode && <button className="btn" disabled={busy} onClick={() => run(() => conversationApi.action(c.id, "reactivate-ai"), "The AI is answering again.")}>Give back to AI</button>}
                {live && <button className="btn" disabled={busy} onClick={() => run(() => conversationApi.action(c.id, "resolve"), "Conversation resolved.")}>Mark resolved</button>}
                {c.status !== "closed" && <button className="btn btn-ghost" disabled={busy} onClick={() => run(() => conversationApi.action(c.id, "close"), "Conversation closed.")}>Close</button>}
                {members.data && (
                  <select className="select" aria-label="Assign to" value={c.assigned_user_id ?? ""} disabled={busy}
                          onChange={(e) => run(() => conversationApi.assign(c.id, e.target.value || null), "Assignment updated.")}>
                    <option value="">Unassigned</option>
                    {members.data.filter((m) => m.role !== "viewer").map((m) => (
                      <option key={m.user_id} value={m.user_id}>{m.user_id === user?.id ? `${m.full_name} (you)` : m.full_name}</option>
                    ))}
                  </select>
                )}
              </div>
            </Card>
          )}
          <Card title="Internal notes">
            <div className="stack-sm">
              {notes.data?.length === 0 && <p className="faint">No notes yet. Customers never see notes.</p>}
              {notes.data?.map((n) => (
                <div key={n.id} className="note">
                  <p>{n.body}</p>
                  <span className="faint">{members.data?.find((m) => m.user_id === n.author_id)?.full_name ?? "Someone"} · {formatDateTime(n.created_at)}</span>
                </div>
              ))}
              {canHandle && (
                <form className="stack-sm" onSubmit={addNote}>
                  <textarea className="textarea" aria-label="New note" placeholder="Add a note for your team" value={note} maxLength={4000} onChange={(e) => setNote(e.target.value)} />
                  <button className="btn btn-sm" disabled={!note.trim()}>Add note</button>
                </form>
              )}
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
