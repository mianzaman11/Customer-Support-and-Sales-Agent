import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { errorMessage } from "../../api/client";
import { kbApi } from "../../api/endpoints";
import type { SearchHit } from "../../api/types";
import { Badge, Card, DataTable, EmptyState, ErrorState, Field, LoadingBlock, Modal, PageHeader, Pagination } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync, useDebounced, useInterval } from "../../hooks/useAsync";
import { formatBytes, formatDateTime } from "../../lib/format";

const ACCEPT = ".pdf,.docx,.txt,.md";
const LIMIT = 20;

export default function KnowledgePage() {
  const { currentOrg, can } = useAuth();
  const canManage = can("admin");
  const toast = useToast();
  const orgId = currentOrg?.organization_id;
  const bases = useAsync(kbApi.bases, [orgId]);
  const [baseId, setBaseId] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const debounced = useDebounced(search);
  const [uploading, setUploading] = useState<{ name: string; pct: number } | null>(null);
  const [drag, setDrag] = useState(false);
  const [newBase, setNewBase] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (bases.data && (!baseId || !bases.data.some((b) => b.id === baseId))) setBaseId(bases.data[0]?.id ?? null);
  }, [bases.data, baseId]);
  useEffect(() => setOffset(0), [baseId, debounced]);

  const docs = useAsync(
    () => (baseId ? kbApi.documents({ knowledge_base_id: baseId, limit: LIMIT, offset, search: debounced }) : Promise.resolve(null)),
    [baseId, offset, debounced],
  );
  const processing = !!docs.data?.items.some((d) => d.status === "pending" || d.status === "processing");
  useInterval(() => void docs.reload(), 3000, processing);

  const upload = async (files: FileList | File[]) => {
    if (!baseId) return;
    for (const file of Array.from(files)) {
      setUploading({ name: file.name, pct: 0 });
      try {
        await kbApi.upload(baseId, file, (pct) => setUploading({ name: file.name, pct }));
        toast(`${file.name} uploaded. Processing has started.`, "success");
      } catch (e) {
        toast(`${file.name}: ${errorMessage(e)}`, "error");
      }
    }
    setUploading(null);
    void docs.reload();
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    if (canManage && e.dataTransfer.files.length) void upload(e.dataTransfer.files);
  };

  const act = async (fn: () => Promise<unknown>, done: string) => {
    try { await fn(); toast(done, "success"); void docs.reload(); } catch (e) { toast(errorMessage(e), "error"); }
  };

  const base = bases.data?.find((b) => b.id === baseId);

  return (
    <>
      <PageHeader eyebrow="Build" title="Knowledge base" description="Agents only answer from the documents in the knowledge bases you link to them."
                  actions={canManage ? <button className="btn" onClick={() => setNewBase(true)}>New knowledge base</button> : undefined} />
      {bases.loading && !bases.data && <LoadingBlock />}
      {bases.error && <ErrorState message={bases.error} onRetry={bases.reload} />}
      {bases.data && bases.data.length === 0 && (
        <EmptyState title="Teach the agent your business" body="Create a knowledge base (for example “Products” or “Policies”), then upload the files your team already uses to answer customers."
                    action={canManage ? <button className="btn btn-primary" onClick={() => setNewBase(true)}>New knowledge base</button> : undefined} />
      )}
      {bases.data && bases.data.length > 0 && (
        <>
          <div className="tabs" role="tablist">
            {bases.data.map((b) => (
              <button key={b.id} role="tab" aria-selected={b.id === baseId} className={b.id === baseId ? "active" : ""}
                      onClick={() => setBaseId(b.id)}>{b.name}</button>
            ))}
          </div>
          {base?.description && <p className="muted">{base.description}</p>}
          {canManage && (
            <div className={`dropzone ${drag ? "drag" : ""}`} role="button" tabIndex={0}
                 onClick={() => fileInput.current?.click()} onKeyDown={(e) => e.key === "Enter" && fileInput.current?.click()}
                 onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}>
              {uploading ? <span>Uploading {uploading.name}… {uploading.pct}%</span>
                : <span><span className="dropzone-icon" aria-hidden>+</span><strong>Drop files here</strong> or click to choose
                    <br /><span className="faint">PDF, Word, text or Markdown · FAQs, price lists, policies and product sheets work best</span></span>}
              <input ref={fileInput} type="file" accept={ACCEPT} multiple hidden
                     onChange={(e) => { if (e.target.files) void upload(e.target.files); e.target.value = ""; }} />
            </div>
          )}
          <div className="toolbar">
            <input className="input" placeholder="Search file names" aria-label="Search file names" value={search} onChange={(e) => setSearch(e.target.value)} />
            {processing && <span className="muted">Processing documents… this list refreshes on its own.</span>}
          </div>
          {docs.error && <ErrorState message={docs.error} onRetry={docs.reload} />}
          {docs.data && docs.data.items.length === 0 && <EmptyState title="No documents" body="Upload files to teach your agent." />}
          {docs.data && docs.data.items.length > 0 && (
            <div className="card">
              <DataTable rows={docs.data.items} columns={[
                { key: "file", header: "File", render: (d) => <span className="truncate" title={d.filename}>{d.filename}</span> },
                { key: "status", header: "Status", render: (d) => (
                  <div className="stack-sm"><Badge value={d.status} />{d.error_message && <span className="faint">{d.error_message}</span>}</div>
                ) },
                { key: "chunks", header: "Chunks", render: (d) => d.chunk_count },
                { key: "size", header: "Size", render: (d) => formatBytes(d.size_bytes) },
                { key: "added", header: "Added", render: (d) => formatDateTime(d.created_at) },
                ...(canManage ? [{ key: "actions", header: "", render: (d: typeof docs.data.items[number]) => (
                  <div className="row">
                    {d.status === "failed" && <button className="btn btn-sm" onClick={() => act(() => kbApi.reprocess(d.id), "Processing again.")}>Retry</button>}
                    <button className="btn btn-sm btn-ghost" onClick={() => act(() => kbApi.remove(d.id), "Document deleted.")}>Delete</button>
                  </div>
                ) }] : []),
              ]} />
              <Pagination total={docs.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
            </div>
          )}
          <SearchPanel />
          {canManage && base && (
            <div><button className="btn btn-sm btn-danger" onClick={() => act(async () => { await kbApi.deleteBase(base.id); await bases.reload(); }, "Knowledge base deleted.")}>
              Delete “{base.name}”
            </button></div>
          )}
        </>
      )}
      <NewBaseModal open={newBase} onClose={() => setNewBase(false)} onCreated={(id) => { setNewBase(false); void bases.reload().then(() => setBaseId(id)); }} />
    </>
  );
}

function SearchPanel() {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setBusy(true);
    setError(null);
    try { setHits(await kbApi.search(query.trim())); } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };

  return (
    <Card title="Try a search" actions={<span className="faint">Shows the passages the agent would read</span>}>
      <form className="row" onSubmit={run}>
        <input className="input grow" aria-label="Search question" placeholder="What is your return policy?" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button className="btn" disabled={busy}>{busy ? "Searching…" : "Search"}</button>
      </form>
      {error && <p className="muted" role="alert">{error}</p>}
      {hits && hits.length === 0 && <p className="muted" style={{ marginTop: 12 }}>Nothing relevant found.</p>}
      {hits && hits.length > 0 && (
        <ul className="list-plain" style={{ marginTop: 12 }}>
          {hits.map((h) => (
            <li key={h.chunk_id} className="note">
              <div className="row-between"><strong>{h.filename}</strong><span className="faint">{Math.round(h.similarity * 100)}% match</span></div>
              <p className="muted">{h.content.length > 400 ? `${h.content.slice(0, 400)}…` : h.content}</p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function NewBaseModal({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (id: string) => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const kb = await kbApi.createBase(name.trim(), description.trim() || undefined);
      setName(""); setDescription("");
      onCreated(kb.id);
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };

  return (
    <Modal title="New knowledge base" open={open} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        {error && <div className="form-error" role="alert">{error}</div>}
        <Field label="Name" htmlFor="kb-name"><input id="kb-name" className="input" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Description" htmlFor="kb-desc"><input id="kb-desc" className="input" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
        <div className="modal-footer">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={busy}>{busy ? "Creating…" : "Create"}</button>
        </div>
      </form>
    </Modal>
  );
}
