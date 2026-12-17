import { useEffect, useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { agentApi, kbApi } from "../../api/endpoints";
import type { Agent, HandoffSettings, LeadSettings } from "../../api/types";
import { Card, ErrorState, Field, LoadingBlock, Modal, PageHeader } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import TestChat from "./TestChat";

const TONES = ["friendly", "professional", "formal", "casual", "enthusiastic"];

interface Form {
  name: string; description: string; business_name: string; welcome_message: string; tone: string;
  languages: string; instructions: string; knowledge_base_ids: string[]; allowed_origins: string;
  is_active: boolean; lead_settings: LeadSettings; handoff_settings: HandoffSettings; keywords: string;
}

const DEFAULT_FORM: Form = {
  name: "", description: "", business_name: "", welcome_message: "Hi! How can I help you today?", tone: "friendly",
  languages: "en", instructions: "", knowledge_base_ids: [], allowed_origins: "", is_active: true,
  lead_settings: { enabled: true, warm_threshold: 35, hot_threshold: 65, ask_for_contact: true, weights: {} },
  handoff_settings: { enabled: true, on_customer_request: true, min_confidence: 0.3, max_unanswered_turns: 2, keywords: [] },
  keywords: "refund, complaint, legal, cancel my order",
};

const lines = (s: string) => s.split(/[\n,]/).map((x) => x.trim()).filter(Boolean);

function toForm(a: Agent): Form {
  return {
    name: a.name, description: a.description ?? "", business_name: a.business_name, welcome_message: a.welcome_message,
    tone: a.tone, languages: a.languages.join(", "), instructions: a.instructions ?? "",
    knowledge_base_ids: a.knowledge_base_ids, allowed_origins: a.allowed_origins.join("\n"), is_active: a.is_active,
    lead_settings: a.lead_settings, handoff_settings: a.handoff_settings, keywords: a.handoff_settings.keywords.join(", "),
  };
}

function toBody(f: Form): Partial<Agent> {
  return {
    name: f.name.trim(), description: f.description.trim() || null, business_name: f.business_name.trim(),
    welcome_message: f.welcome_message.trim(), tone: f.tone, languages: lines(f.languages),
    instructions: f.instructions.trim() || null, knowledge_base_ids: f.knowledge_base_ids,
    allowed_origins: lines(f.allowed_origins), is_active: f.is_active, lead_settings: f.lead_settings,
    handoff_settings: { ...f.handoff_settings, keywords: lines(f.keywords) },
  };
}

export default function AgentEditorPage() {
  const { id } = useParams();
  const isNew = !id || id === "new";
  const { can } = useAuth();
  const canEdit = can("admin");
  const navigate = useNavigate();
  const toast = useToast();
  const agent = useAsync(() => (isNew ? Promise.resolve(null) : agentApi.get(id!)), [id]);
  const bases = useAsync(kbApi.bases, []);
  const [form, setForm] = useState<Form>(DEFAULT_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => { if (agent.data) setForm(toForm(agent.data)); }, [agent.data]);

  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => ({ ...f, [key]: value }));

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (isNew) {
        const created = await agentApi.create(toBody(form));
        toast("Agent created.", "success");
        navigate(`/app/agents/${created.id}`, { replace: true });
      } else {
        agent.setData(await agentApi.update(id!, toBody(form)));
        toast("Changes saved.", "success");
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const rotate = async () => {
    try {
      agent.setData(await agentApi.rotateKey(id!));
      toast("New public key created. Update the snippet on your website.", "success");
    } catch (err) { toast(errorMessage(err), "error"); }
  };

  const remove = async () => {
    try {
      await agentApi.remove(id!);
      toast("Agent deleted.", "success");
      navigate("/app/agents");
    } catch (err) { toast(errorMessage(err), "error"); }
  };

  const copy = async (text: string) => {
    try { await navigator.clipboard.writeText(text); toast("Copied.", "success"); }
    catch { toast("Copy failed. Select the text and copy it manually.", "error"); }
  };

  if (!isNew && agent.loading && !agent.data) return <LoadingBlock />;
  if (agent.error) return <ErrorState message={agent.error} onRetry={agent.reload} />;
  const a = agent.data;

  return (
    <>
      <PageHeader title={isNew ? "New agent" : a?.name ?? "Agent"}
                  description={isNew ? "Tell the agent who it works for and what it may answer from." : undefined}
                  actions={!isNew && canEdit ? <button className="btn btn-danger" onClick={() => setConfirmDelete(true)}>Delete</button> : undefined} />
      <div className={isNew ? "" : "split"}>
        <form className="stack" onSubmit={save}>
          {error && <div className="form-error" role="alert">{error}</div>}
          <fieldset disabled={!canEdit} className="stack" style={{ border: 0, padding: 0, margin: 0 }}>
            <Card title="Basics">
              <div className="form-grid">
                <Field label="Agent name" htmlFor="name">
                  <input id="name" className="input" required maxLength={120} value={form.name} onChange={(e) => set("name", e.target.value)} />
                </Field>
                <Field label="Business name" htmlFor="business_name">
                  <input id="business_name" className="input" required maxLength={200} value={form.business_name} onChange={(e) => set("business_name", e.target.value)} />
                </Field>
                <Field label="Tone" htmlFor="tone">
                  <select id="tone" className="select" value={form.tone} onChange={(e) => set("tone", e.target.value)}>
                    {TONES.map((t) => <option key={t} value={t}>{t[0].toUpperCase() + t.slice(1)}</option>)}
                  </select>
                </Field>
                <Field label="Languages" htmlFor="languages" hint="Codes such as en, ur, es">
                  <input id="languages" className="input" value={form.languages} onChange={(e) => set("languages", e.target.value)} />
                </Field>
                <div className="span-2">
                  <Field label="Welcome message" htmlFor="welcome">
                    <input id="welcome" className="input" required maxLength={1000} value={form.welcome_message} onChange={(e) => set("welcome_message", e.target.value)} />
                  </Field>
                </div>
                <div className="span-2">
                  <Field label="Description" htmlFor="description" hint="Internal note, not shown to customers">
                    <input id="description" className="input" maxLength={1000} value={form.description} onChange={(e) => set("description", e.target.value)} />
                  </Field>
                </div>
                <div className="span-2">
                  <Field label="Business instructions" htmlFor="instructions"
                         hint="For example: always mention free shipping over $50. These cannot override the safety rules.">
                    <textarea id="instructions" className="textarea" maxLength={4000} value={form.instructions} onChange={(e) => set("instructions", e.target.value)} />
                  </Field>
                </div>
                <label className="checkbox span-2">
                  <input type="checkbox" checked={form.is_active} onChange={(e) => set("is_active", e.target.checked)} /> Active
                </label>
              </div>
            </Card>

            <Card title="Knowledge">
              {bases.data && bases.data.length === 0 && <p className="muted">No knowledge bases yet. Create one under Knowledge base.</p>}
              <div className="stack-sm">
                {bases.data?.map((kb) => (
                  <label key={kb.id} className="checkbox">
                    <input type="checkbox" checked={form.knowledge_base_ids.includes(kb.id)}
                           onChange={(e) => set("knowledge_base_ids", e.target.checked
                             ? [...form.knowledge_base_ids, kb.id] : form.knowledge_base_ids.filter((x) => x !== kb.id))} />
                    {kb.name}
                  </label>
                ))}
              </div>
            </Card>

            <Card title="Leads">
              <div className="form-grid">
                <label className="checkbox"><input type="checkbox" checked={form.lead_settings.enabled}
                  onChange={(e) => set("lead_settings", { ...form.lead_settings, enabled: e.target.checked })} /> Detect leads</label>
                <label className="checkbox"><input type="checkbox" checked={form.lead_settings.ask_for_contact}
                  onChange={(e) => set("lead_settings", { ...form.lead_settings, ask_for_contact: e.target.checked })} /> Ask interested buyers for contact details</label>
                <Field label="Warm from score" htmlFor="warm">
                  <input id="warm" className="input" type="number" min={0} max={100} value={form.lead_settings.warm_threshold}
                         onChange={(e) => set("lead_settings", { ...form.lead_settings, warm_threshold: Number(e.target.value) })} />
                </Field>
                <Field label="Hot from score" htmlFor="hot">
                  <input id="hot" className="input" type="number" min={1} max={100} value={form.lead_settings.hot_threshold}
                         onChange={(e) => set("lead_settings", { ...form.lead_settings, hot_threshold: Number(e.target.value) })} />
                </Field>
              </div>
            </Card>

            <Card title="Human handoff">
              <div className="form-grid">
                <label className="checkbox"><input type="checkbox" checked={form.handoff_settings.enabled}
                  onChange={(e) => set("handoff_settings", { ...form.handoff_settings, enabled: e.target.checked })} /> Automatic handoff</label>
                <label className="checkbox"><input type="checkbox" checked={form.handoff_settings.on_customer_request}
                  onChange={(e) => set("handoff_settings", { ...form.handoff_settings, on_customer_request: e.target.checked })} /> When the customer asks for a person</label>
                <Field label="Minimum confidence" htmlFor="minconf" hint="0 to 1. Lower answers go to a human.">
                  <input id="minconf" className="input" type="number" step={0.05} min={0} max={1} value={form.handoff_settings.min_confidence}
                         onChange={(e) => set("handoff_settings", { ...form.handoff_settings, min_confidence: Number(e.target.value) })} />
                </Field>
                <Field label="Unanswered turns before handoff" htmlFor="turns">
                  <input id="turns" className="input" type="number" min={1} max={10} value={form.handoff_settings.max_unanswered_turns}
                         onChange={(e) => set("handoff_settings", { ...form.handoff_settings, max_unanswered_turns: Number(e.target.value) })} />
                </Field>
                <div className="span-2">
                  <Field label="Handoff keywords" htmlFor="keywords" hint="Comma separated">
                    <input id="keywords" className="input" value={form.keywords} onChange={(e) => set("keywords", e.target.value)} />
                  </Field>
                </div>
              </div>
            </Card>

            <Card title="Website">
              <Field label="Allowed websites" htmlFor="origins"
                     hint="One per line, for example https://shop.example.com. Leave empty to allow any site.">
                <textarea id="origins" className="textarea" value={form.allowed_origins} onChange={(e) => set("allowed_origins", e.target.value)} />
              </Field>
            </Card>

            {canEdit && (
              <div className="row">
                <button className="btn btn-primary" disabled={saving}>{saving ? "Saving…" : isNew ? "Create agent" : "Save changes"}</button>
                <button type="button" className="btn btn-ghost" onClick={() => navigate("/app/agents")}>Cancel</button>
              </div>
            )}
          </fieldset>
        </form>

        {!isNew && a && (
          <div className="stack">
            <Card title="Test chat"><TestChat agentId={a.id} welcome={a.welcome_message} /></Card>
            <Card title="Embed on your website">
              <div className="stack-sm">
                <p className="muted">Paste this before the closing body tag.</p>
                <pre className="code-block">{a.embed_snippet}</pre>
                <div className="row">
                  <button className="btn btn-sm" onClick={() => copy(a.embed_snippet)}>Copy snippet</button>
                  {canEdit && <button className="btn btn-sm btn-ghost" onClick={rotate}>Rotate key</button>}
                </div>
              </div>
            </Card>
          </div>
        )}
      </div>
      <Modal title="Delete agent?" open={confirmDelete} onClose={() => setConfirmDelete(false)}
             footer={<><button className="btn" onClick={() => setConfirmDelete(false)}>Cancel</button>
               <button className="btn btn-primary" onClick={remove}>Delete agent</button></>}>
        <p>The widget on your website will stop working. Past conversations and leads are kept.</p>
      </Modal>
    </>
  );
}
