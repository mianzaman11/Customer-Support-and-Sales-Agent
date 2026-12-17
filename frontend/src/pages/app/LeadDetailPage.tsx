import { Fragment, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { leadApi } from "../../api/endpoints";
import type { Lead, LeadStatus } from "../../api/types";
import { Badge, Card, ErrorState, Field, LoadingBlock, PageHeader } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDateTime, humanize } from "../../lib/format";

const STATUSES: LeadStatus[] = ["new", "contacted", "qualified", "won", "lost"];

export default function LeadDetailPage() {
  const { id } = useParams();
  const { can } = useAuth();
  const canManage = can("support_agent");
  const toast = useToast();
  const lead = useAsync(() => leadApi.get(id!), [id]);
  const [contact, setContact] = useState({ name: "", email: "", phone: "", company: "" });
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const l = lead.data;
    if (l) setContact({ name: l.name ?? "", email: l.email ?? "", phone: l.phone ?? "", company: l.company ?? "" });
  }, [lead.data]);

  const patch = async (body: Partial<Lead>, done: string) => {
    setSaving(true);
    try {
      const updated = await leadApi.update(id!, body);
      lead.setData((prev) => ({ ...prev!, ...updated }));
      toast(done, "success");
    } catch (e) { toast(errorMessage(e), "error"); } finally { setSaving(false); }
  };

  const saveContact = (e: FormEvent) => {
    e.preventDefault();
    void patch({ name: contact.name || null, email: contact.email || null, phone: contact.phone || null, company: contact.company || null }, "Contact saved.");
  };

  const addNote = async (e: FormEvent) => {
    e.preventDefault();
    if (!note.trim()) return;
    try {
      const n = await leadApi.addNote(id!, note.trim());
      lead.setData((prev) => ({ ...prev!, notes: [...prev!.notes, n] }));
      setNote("");
    } catch (err) { toast(errorMessage(err), "error"); }
  };

  if (lead.loading && !lead.data) return <LoadingBlock />;
  if (lead.error) return <ErrorState message={lead.error} onRetry={lead.reload} />;
  const l = lead.data!;
  const signals = Object.entries(l.signals ?? {}).filter(([, v]) => v !== null && v !== false && v !== "" && !(Array.isArray(v) && v.length === 0));

  return (
    <>
      <PageHeader eyebrow="Inbox / Leads" title={l.name ?? "Unnamed lead"} description={`Score ${l.score} · ${humanize(l.temperature)}`}
                  actions={<>
                    <Link to={`/app/conversations/${l.conversation_id}`} className="btn">Open conversation</Link>
                    <Link to="/app/leads" className="btn btn-ghost">Back</Link>
                  </>} />
      <div className="grid-2">
        <div className="stack">
          <Card title="Why this score">
            {l.score_breakdown.length === 0 ? <p className="muted">No buying signals found yet.</p> : (
              <table className="table">
                <tbody>
                  {l.score_breakdown.map((b) => (
                    <tr key={b.signal}><td>{humanize(b.signal)}</td><td className="muted">{b.detail}</td><td><strong>+{b.points}</strong></td></tr>
                  ))}
                  <tr><td><strong>Total</strong></td><td /><td><strong>{l.score}</strong></td></tr>
                </tbody>
              </table>
            )}
          </Card>
          {signals.length > 0 && (
            <Card title="What the customer told us">
              <dl className="kv">
                {signals.map(([k, v]) => <Fragment key={k}><dt>{humanize(k)}</dt><dd>{Array.isArray(v) ? v.join(", ") : String(v)}</dd></Fragment>)}
              </dl>
            </Card>
          )}
        </div>
        <div className="stack">
          <Card title="Status">
            <div className="row">
              <Badge value={l.status} />
              {canManage && (
                <select className="select" aria-label="Lead status" value={l.status} disabled={saving}
                        onChange={(e) => patch({ status: e.target.value as LeadStatus }, "Status updated.")}>
                  {STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
                </select>
              )}
            </div>
          </Card>
          <Card title="Contact">
            <form className="stack" onSubmit={saveContact}>
              <fieldset disabled={!canManage || saving} className="form-grid" style={{ border: 0, padding: 0, margin: 0 }}>
                {(["name", "email", "phone", "company"] as const).map((k) => (
                  <Field key={k} label={humanize(k)} htmlFor={`lead-${k}`}>
                    <input id={`lead-${k}`} className="input" type={k === "email" ? "email" : "text"} value={contact[k]}
                           onChange={(e) => setContact((c) => ({ ...c, [k]: e.target.value }))} />
                  </Field>
                ))}
              </fieldset>
              {canManage && <div><button className="btn btn-sm" disabled={saving}>Save contact</button></div>}
            </form>
          </Card>
          <Card title="Notes">
            <div className="stack-sm">
              {l.notes.length === 0 && <p className="faint">No notes yet.</p>}
              {l.notes.map((n) => <div key={n.id} className="note"><p>{n.body}</p><span className="faint">{formatDateTime(n.created_at)}</span></div>)}
              {canManage && (
                <form className="stack-sm" onSubmit={addNote}>
                  <textarea className="textarea" aria-label="New note" value={note} maxLength={5000} onChange={(e) => setNote(e.target.value)} placeholder="Called, sent a quote…" />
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
