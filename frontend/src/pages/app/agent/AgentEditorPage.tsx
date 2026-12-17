import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { errorMessage } from "../../../api/client";
import { agentApi, kbApi } from "../../../api/endpoints";
import type { Agent, HandoffSettings, LeadSettings } from "../../../api/types";
import { ErrorState, LoadingBlock, Modal, PageHeader } from "../../../components/ui";
import { useAuth } from "../../../context/AuthContext";
import { useToast } from "../../../context/ToastContext";
import { useAsync } from "../../../hooks/useAsync";
import TestChat from "../TestChat";
import { HANDOFF_LEVELS, INSTRUCTION_SNIPPETS, LANGUAGES, TEMPLATES, TONES, type AgentTemplate } from "./templates";

interface Form {
  name: string; description: string; business_name: string; welcome_message: string; tone: string;
  languages: string[]; instructions: string; knowledge_base_ids: string[]; allowed_origins: string;
  is_active: boolean; lead_settings: LeadSettings; handoff_settings: HandoffSettings; keywords: string;
}

const DEFAULT_LEADS: LeadSettings = { enabled: true, warm_threshold: 35, hot_threshold: 65, ask_for_contact: true, weights: {} };
const DEFAULT_HANDOFF: HandoffSettings = {
  enabled: true, on_customer_request: true, min_confidence: 0.3, max_unanswered_turns: 2, keywords: [],
};

function fromTemplate(t: AgentTemplate | null, businessName: string, kbIds: string[]): Form {
  return {
    name: t?.name ?? "", description: "", business_name: businessName,
    welcome_message: t?.welcome ?? "Hi! How can I help you today?", tone: t?.tone ?? "friendly",
    languages: ["en"], instructions: t?.instructions ?? "", knowledge_base_ids: kbIds, allowed_origins: "",
    is_active: true, lead_settings: { ...DEFAULT_LEADS, enabled: t?.leads ?? true, ask_for_contact: t?.askForContact ?? true },
    handoff_settings: DEFAULT_HANDOFF,
    keywords: (t?.keywords ?? ["refund", "complaint", "legal", "cancel my order"]).join(", "),
  };
}

function fromAgent(a: Agent): Form {
  return {
    name: a.name, description: a.description ?? "", business_name: a.business_name, welcome_message: a.welcome_message,
    tone: a.tone, languages: a.languages, instructions: a.instructions ?? "", knowledge_base_ids: a.knowledge_base_ids,
    allowed_origins: a.allowed_origins.join("\n"), is_active: a.is_active, lead_settings: a.lead_settings,
    handoff_settings: a.handoff_settings, keywords: a.handoff_settings.keywords.join(", "),
  };
}

const list = (s: string) => s.split(/[\n,]/).map((x) => x.trim()).filter(Boolean);

function toBody(f: Form): Partial<Agent> {
  return {
    name: f.name.trim(), description: f.description.trim() || null, business_name: f.business_name.trim(),
    welcome_message: f.welcome_message.trim(), tone: f.tone, languages: f.languages.length ? f.languages : ["en"],
    instructions: f.instructions.trim() || null, knowledge_base_ids: f.knowledge_base_ids,
    allowed_origins: list(f.allowed_origins), is_active: f.is_active, lead_settings: f.lead_settings,
    handoff_settings: { ...f.handoff_settings, keywords: list(f.keywords) },
  };
}

export default function AgentEditorPage() {
  const { id } = useParams();
  const isNew = !id || id === "new";
  const { can, currentOrg } = useAuth();
  const canEdit = can("admin");
  const navigate = useNavigate();
  const toast = useToast();
  const agent = useAsync(() => (isNew ? Promise.resolve(null) : agentApi.get(id!)), [id]);
  const bases = useAsync(kbApi.bases, [currentOrg?.organization_id]);
  const [template, setTemplate] = useState<AgentTemplate | null | undefined>(isNew ? undefined : null);
  const [form, setForm] = useState<Form | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => { if (agent.data) setForm(fromAgent(agent.data)); }, [agent.data]);

  const choose = (t: AgentTemplate | null) => {
    setTemplate(t);
    const kbIds = bases.data?.length === 1 ? [bases.data[0].id] : [];
    setForm(fromTemplate(t, currentOrg?.organization_name ?? "", kbIds));
  };

  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => (f ? { ...f, [key]: value } : f));

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setError(null);
    try {
      if (isNew) {
        const created = await agentApi.create(toBody(form));
        toast("Agent created. Try it in the test chat.", "success");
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
      toast("New key created. Update the snippet on your website.", "success");
    } catch (err) { toast(errorMessage(err), "error"); }
  };

  const remove = async () => {
    try { await agentApi.remove(id!); toast("Agent deleted.", "success"); navigate("/app/agents"); }
    catch (err) { toast(errorMessage(err), "error"); }
  };

  const copy = async (text: string) => {
    try { await navigator.clipboard.writeText(text); toast("Copied.", "success"); }
    catch { toast("Copy failed. Select the text and copy it manually.", "error"); }
  };

  if (!isNew && agent.loading && !agent.data) return <LoadingBlock />;
  if (agent.error) return <ErrorState message={agent.error} onRetry={agent.reload} />;

  if (isNew && template === undefined) {
    return (
      <>
        <PageHeader eyebrow="Agents / New" title="What should this agent do?"
                    description="Pick a starting point. Everything it fills in can be changed on the next screen." />
        <div className="template-grid">
          {TEMPLATES.map((t, i) => (
            <button key={t.id} className="template" onClick={() => choose(t)} disabled={!bases.data}>
              <span className="template-num">{String(i + 1).padStart(2, "0")}</span>
              <strong>{t.title}</strong>
              <span className="muted">{t.summary}</span>
              <span className="template-cta">Use this →</span>
            </button>
          ))}
        </div>
        <div><button className="btn btn-ghost" onClick={() => choose(null)} disabled={!bases.data}>Start from scratch</button></div>
      </>
    );
  }

  if (!form) return <LoadingBlock />;
  const a = agent.data;
  const noKnowledge = bases.data && bases.data.length === 0;
  const level = HANDOFF_LEVELS.reduce((best, l) =>
    Math.abs(l.value - form.handoff_settings.min_confidence) < Math.abs(best.value - form.handoff_settings.min_confidence) ? l : best);

  return (
    <>
      <PageHeader eyebrow={isNew ? `Agents / New / ${template?.title ?? "Blank"}` : "Agents"}
                  title={isNew ? "Set up your agent" : a?.name ?? "Agent"}
                  description={isNew ? "Three things are required: a name, your business name and the documents it may answer from." : undefined}
                  actions={!isNew && canEdit ? <button className="btn btn-ghost" onClick={() => setConfirmDelete(true)}>Delete agent</button> : undefined} />
      <div className={isNew ? "editor-single" : "split"}>
        <form className="stack-lg" onSubmit={save}>
          {error && <div className="form-error" role="alert">{error}</div>}
          <fieldset disabled={!canEdit} className="fieldset-reset stack-lg">
            <Section num="01" title="The basics">
              <Row label="Agent name" htmlFor="name" help="Shown at the top of the chat window. Example: “Ava from Acme” or “Support”.">
                <input id="name" className="input" required maxLength={120} value={form.name} onChange={(e) => set("name", e.target.value)} />
              </Row>
              <Row label="Business name" htmlFor="business_name" help="The company the agent speaks for. It will only answer about this business.">
                <input id="business_name" className="input" required maxLength={200} value={form.business_name} onChange={(e) => set("business_name", e.target.value)} />
              </Row>
              <Row label="Answers from" help="The agent only answers from documents in the knowledge bases you tick. It will say so when something isn't covered.">
                {noKnowledge ? (
                  <p className="callout">You have no documents yet. <Link to="/app/knowledge">Upload your FAQ, price list or policies</Link> first, then come back. You can still create the agent now.</p>
                ) : (
                  <div className="check-list">
                    {bases.data?.map((kb) => (
                      <label key={kb.id} className="check-card">
                        <input type="checkbox" checked={form.knowledge_base_ids.includes(kb.id)}
                               onChange={(e) => set("knowledge_base_ids", e.target.checked
                                 ? [...form.knowledge_base_ids, kb.id] : form.knowledge_base_ids.filter((x) => x !== kb.id))} />
                        <span><strong>{kb.name}</strong>{kb.description && <span className="faint"> · {kb.description}</span>}</span>
                      </label>
                    ))}
                  </div>
                )}
              </Row>
            </Section>

            <Section num="02" title="How it talks">
              <Row label="Tone" help="How replies sound. The example shows the same answer in each tone.">
                <div className="choice-grid">
                  {TONES.map((t) => (
                    <label key={t.value} className={`choice ${form.tone === t.value ? "selected" : ""}`}>
                      <input type="radio" name="tone" value={t.value} checked={form.tone === t.value} onChange={() => set("tone", t.value)} />
                      <strong>{t.label}</strong>
                      <span className="faint">“{t.example}”</span>
                    </label>
                  ))}
                </div>
              </Row>
              <Row label="First message" htmlFor="welcome" help="What customers see before they type. Say what the agent can help with.">
                <input id="welcome" className="input" required maxLength={1000} value={form.welcome_message} onChange={(e) => set("welcome_message", e.target.value)} />
              </Row>
              <Row label="Languages" help="The agent replies in the customer's language if it is ticked here, otherwise in the first one.">
                <div className="chips">
                  {LANGUAGES.map((l) => {
                    const on = form.languages.includes(l.code);
                    return (
                      <button type="button" key={l.code} className={`chip ${on ? "on" : ""}`} aria-pressed={on}
                              onClick={() => set("languages", on ? form.languages.filter((c) => c !== l.code) : [...form.languages, l.code])}>
                        {l.label}
                      </button>
                    );
                  })}
                </div>
              </Row>
            </Section>

            <Section num="03" title="Leads and handoff">
              <Toggle checked={form.lead_settings.enabled} onChange={(v) => set("lead_settings", { ...form.lead_settings, enabled: v })}
                      label="Spot interested buyers" help="Scores each conversation for buying signals (budget, quantity, urgency) and lists good ones under Leads." />
              <Toggle checked={form.lead_settings.ask_for_contact} onChange={(v) => set("lead_settings", { ...form.lead_settings, ask_for_contact: v })}
                      label="Ask buyers for their contact details" help="When someone is ready to buy, the agent politely asks for a name and email." />
              <Toggle checked={form.handoff_settings.on_customer_request} onChange={(v) => set("handoff_settings", { ...form.handoff_settings, on_customer_request: v })}
                      label="Bring in a person when the customer asks" help="“Can I talk to a human?” moves the chat to your team." />
              <Row label="Hand over when unsure" help={level.hint}>
                <div className="segmented" role="radiogroup">
                  {HANDOFF_LEVELS.map((l) => (
                    <button type="button" key={l.label} role="radio" aria-checked={level.value === l.value}
                            className={level.value === l.value ? "on" : ""}
                            onClick={() => set("handoff_settings", { ...form.handoff_settings, enabled: true, min_confidence: l.value })}>
                      {l.label}
                    </button>
                  ))}
                </div>
              </Row>
              <Row label="Words that need a person" htmlFor="keywords" help="If a message contains one of these, your team takes over. Separate with commas.">
                <input id="keywords" className="input" value={form.keywords} onChange={(e) => set("keywords", e.target.value)} />
              </Row>
            </Section>

            <details className="advanced">
              <summary>Advanced settings <span className="faint">instructions, website security, score thresholds</span></summary>
              <div className="stack-lg">
                <Row label="Extra instructions" htmlFor="instructions"
                     help="Rules specific to your business. They cannot make the agent invent facts; prices and policies still come from your documents.">
                  <textarea id="instructions" className="textarea" rows={5} maxLength={4000} value={form.instructions}
                            onChange={(e) => set("instructions", e.target.value)} placeholder="One rule per line" />
                  <div className="chips">
                    {INSTRUCTION_SNIPPETS.map((snip) => (
                      <button type="button" key={snip} className="chip"
                              onClick={() => set("instructions", form.instructions ? `${form.instructions.trimEnd()}\n${snip}` : snip)}>
                        + {snip}
                      </button>
                    ))}
                  </div>
                </Row>
                <Row label="Allowed websites" htmlFor="origins"
                     help="Only these sites can show the chat. One per line, e.g. https://shop.example.com. Empty means any site.">
                  <textarea id="origins" className="textarea" rows={3} value={form.allowed_origins} onChange={(e) => set("allowed_origins", e.target.value)} />
                </Row>
                <Row label="Lead score thresholds" help="Scores run from 0 to 100. Warm and hot leads are highlighted for your team.">
                  <div className="row">
                    <label className="inline-field">Warm from
                      <input className="input input-sm" type="number" min={0} max={100} value={form.lead_settings.warm_threshold}
                             onChange={(e) => set("lead_settings", { ...form.lead_settings, warm_threshold: Number(e.target.value) })} />
                    </label>
                    <label className="inline-field">Hot from
                      <input className="input input-sm" type="number" min={1} max={100} value={form.lead_settings.hot_threshold}
                             onChange={(e) => set("lead_settings", { ...form.lead_settings, hot_threshold: Number(e.target.value) })} />
                    </label>
                  </div>
                </Row>
                <Row label="Unanswered replies before handoff" help="How many weak answers in a row before your team is asked to step in.">
                  <input className="input input-sm" type="number" min={1} max={10} value={form.handoff_settings.max_unanswered_turns}
                         onChange={(e) => set("handoff_settings", { ...form.handoff_settings, max_unanswered_turns: Number(e.target.value) })} />
                </Row>
                <Row label="Internal note" htmlFor="description" help="Only your team sees this.">
                  <input id="description" className="input" maxLength={1000} value={form.description} onChange={(e) => set("description", e.target.value)} />
                </Row>
                <Toggle checked={form.is_active} onChange={(v) => set("is_active", v)} label="Agent is live"
                        help="Turn off to pause the website chat without deleting anything." />
              </div>
            </details>
          </fieldset>

          {canEdit && (
            <div className="save-bar">
              <button className="btn btn-primary" disabled={saving}>{saving ? "Saving…" : isNew ? "Create agent" : "Save changes"}</button>
              {isNew ? <button type="button" className="btn btn-ghost" onClick={() => setTemplate(undefined)}>Back to templates</button>
                : <button type="button" className="btn btn-ghost" onClick={() => a && setForm(fromAgent(a))}>Discard changes</button>}
            </div>
          )}
        </form>

        {!isNew && a && (
          <aside className="stack-lg sticky-col">
            <div className="panel">
              <div className="panel-head"><span className="eyebrow">Try it</span><h3>Test chat</h3></div>
              <TestChat agentId={a.id} welcome={a.welcome_message} />
            </div>
            <div className="panel">
              <div className="panel-head"><span className="eyebrow">Go live</span><h3>Add to your website</h3></div>
              <p className="muted">Paste this just before <code>&lt;/body&gt;</code> on every page where the chat should appear.</p>
              <pre className="code-block">{a.embed_snippet}</pre>
              <div className="row">
                <button className="btn btn-sm" onClick={() => copy(a.embed_snippet)}>Copy snippet</button>
                {canEdit && <button className="btn btn-sm btn-ghost" onClick={rotate}>Rotate key</button>}
              </div>
            </div>
          </aside>
        )}
      </div>
      <Modal title="Delete this agent?" open={confirmDelete} onClose={() => setConfirmDelete(false)}
             footer={<><button className="btn" onClick={() => setConfirmDelete(false)}>Cancel</button>
               <button className="btn btn-primary" onClick={remove}>Delete agent</button></>}>
        <p>The chat on your website stops working. Past conversations and leads are kept.</p>
      </Modal>
    </>
  );
}

function Section({ num, title, children }: { num: string; title: string; children: ReactNode }) {
  return (
    <section className="form-section">
      <header><span className="section-num">{num}</span><h2>{title}</h2></header>
      <div className="form-section-body">{children}</div>
    </section>
  );
}

function Row({ label, help, htmlFor, children }: { label: string; help: string; htmlFor?: string; children: ReactNode }) {
  return (
    <div className="form-row">
      <div className="form-row-label">
        <label htmlFor={htmlFor}>{label}</label>
        <p>{help}</p>
      </div>
      <div className="form-row-control">{children}</div>
    </div>
  );
}

function Toggle({ checked, onChange, label, help }: { checked: boolean; onChange: (v: boolean) => void; label: string; help: string }) {
  return (
    <label className="toggle-row">
      <span className="switch"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /><span /></span>
      <span><strong>{label}</strong><span className="faint">{help}</span></span>
    </label>
  );
}
