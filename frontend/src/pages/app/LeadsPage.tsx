import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { leadApi } from "../../api/endpoints";
import type { Job } from "../../api/types";
import { Badge, DataTable, EmptyState, ErrorState, LoadingBlock, PageHeader, Pagination } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync, useDebounced, useInterval } from "../../hooks/useAsync";
import { formatDate, humanize } from "../../lib/format";

const LIMIT = 20;

export default function LeadsPage() {
  const { currentOrg, can } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const temperature = params.get("temperature") ?? "";
  const status = params.get("status") ?? "";
  const [search, setSearch] = useState("");
  const debounced = useDebounced(search);
  const [offset, setOffset] = useState(0);
  const [job, setJob] = useState<Job | null>(null);
  const downloaded = useRef<string | null>(null);

  useEffect(() => setOffset(0), [temperature, status, debounced]);
  const filters = { temperature, status, search: debounced };
  const list = useAsync(() => leadApi.list({ ...filters, sort: "-score", limit: LIMIT, offset }),
    [currentOrg?.organization_id, temperature, status, debounced, offset]);

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    setParams(next, { replace: true });
  };

  const startExport = async () => {
    try { setJob(await leadApi.startExport(filters)); toast("Preparing your CSV file…", "info"); }
    catch (e) { toast(errorMessage(e), "error"); }
  };

  const jobActive = !!job && (job.status === "pending" || job.status === "running");
  useInterval(async () => {
    if (!job) return;
    try { setJob(await leadApi.job(job.id)); } catch (e) { toast(errorMessage(e), "error"); setJob(null); }
  }, 1500, jobActive);

  useEffect(() => {
    if (!job || downloaded.current === job.id) return;
    if (job.status === "failed") { toast(job.error_message ?? "Export failed.", "error"); downloaded.current = job.id; }
    if (job.status === "completed" && job.download_url) {
      downloaded.current = job.id;
      leadApi.download(job.download_url).then((blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `leads-${new Date().toISOString().slice(0, 10)}.csv`;
        a.click();
        URL.revokeObjectURL(url);
      }).catch((e) => toast(errorMessage(e), "error"));
    }
  }, [job, toast]);

  return (
    <>
      <PageHeader eyebrow="Inbox" title="Leads" description="Customers who showed buying intent, scored from what they said."
                  actions={can("admin") ? <button className="btn" onClick={startExport} disabled={jobActive}>{jobActive ? "Exporting…" : "Export CSV"}</button> : undefined} />
      <div className="toolbar">
        <select className="select" aria-label="Temperature" value={temperature} onChange={(e) => update("temperature", e.target.value)}>
          <option value="">All temperatures</option>
          {["hot", "warm", "cold"].map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
        </select>
        <select className="select" aria-label="Status" value={status} onChange={(e) => update("status", e.target.value)}>
          <option value="">All statuses</option>
          {["new", "contacted", "qualified", "won", "lost"].map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </select>
        <input className="input" placeholder="Search name, email, company" aria-label="Search leads" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>
      {list.loading && !list.data && <LoadingBlock />}
      {list.error && <ErrorState message={list.error} onRetry={list.reload} />}
      {list.data && list.data.items.length === 0 && <EmptyState title="No leads yet" body="Leads appear when customers ask about buying, prices or quantities." />}
      {list.data && list.data.items.length > 0 && (
        <div className="card">
          <DataTable rows={list.data.items} onRowClick={(l) => navigate(`/app/leads/${l.id}`)} columns={[
            { key: "name", header: "Contact", render: (l) => (
              <div className="stack-sm" style={{ gap: 0 }}><strong>{l.name ?? "Unknown"}</strong><span className="faint">{l.email ?? l.phone ?? "No contact yet"}</span></div>
            ) },
            { key: "interest", header: "Interested in", render: (l) => <span className="truncate">{l.product_interest ?? "—"}</span> },
            { key: "score", header: "Score", render: (l) => <strong>{l.score}</strong> },
            { key: "temp", header: "Temperature", render: (l) => <Badge value={l.temperature} /> },
            { key: "status", header: "Status", render: (l) => <Badge value={l.status} /> },
            { key: "created", header: "Created", render: (l) => formatDate(l.created_at) },
          ]} />
          <Pagination total={list.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
        </div>
      )}
    </>
  );
}
