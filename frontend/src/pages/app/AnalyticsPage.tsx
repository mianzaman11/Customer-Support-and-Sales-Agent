import { Fragment, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { analyticsApi } from "../../api/endpoints";
import type { SeriesPoint } from "../../api/types";
import { Card, ErrorState, LoadingBlock, PageHeader, StatCard } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useAsync } from "../../hooks/useAsync";
import { formatNumber, humanize, percent } from "../../lib/format";

const RANGES = [7, 30, 90];
const INK = "#0d0d0d";
const GRID = "#e4e4e0";
const AXIS = { fontSize: 10.5, fill: "#9a9a96", fontFamily: "Geist Mono Variable, ui-monospace, monospace" };

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

const shortDay = (day: string) => new Date(`${day}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });

/** One measure per chart, one ink. Monochrome keeps the page calm and avoids colour-only meaning. */
function DailyChart({ title, data, dataKey, kind }: { title: string; data: SeriesPoint[]; dataKey: keyof SeriesPoint; kind: "line" | "bar" }) {
  const common = (
    <>
      <CartesianGrid stroke={GRID} vertical={false} />
      <XAxis dataKey="day" tickFormatter={shortDay} tick={AXIS} axisLine={false} tickLine={false} minTickGap={24} />
      <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} width={32} />
      <Tooltip labelFormatter={(d) => shortDay(String(d))} cursor={{ fill: "#f4f4f4", stroke: "#cfcfcf" }}
               contentStyle={{ border: "1px solid #e5e5e5", borderRadius: 6, fontSize: 12 }} />
    </>
  );
  return (
    <Card title={title}>
      <div style={{ height: 220 }} role="img" aria-label={`${title} per day`}>
        <ResponsiveContainer width="100%" height="100%">
          {kind === "line" ? (
            <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              {common}
              <Line type="monotone" dataKey={dataKey} name={title} stroke={INK} strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
            </LineChart>
          ) : (
            <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              {common}
              <Bar dataKey={dataKey} name={title} fill={INK} radius={[4, 4, 0, 0]} maxBarSize={18} />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

export default function AnalyticsPage() {
  const { currentOrg } = useAuth();
  const [days, setDays] = useState(30);
  const [showTable, setShowTable] = useState(false);
  const range = { date_from: isoDaysAgo(days - 1), date_to: isoDaysAgo(0) };
  const orgId = currentOrg?.organization_id;
  const overview = useAsync(() => analyticsApi.overview(range), [orgId, days]);
  const series = useAsync(() => analyticsApi.series(range), [orgId, days]);
  const leads = useAsync(() => analyticsApi.leads(range), [orgId, days]);

  const picker = (
    <div className="row" role="group" aria-label="Date range">
      {RANGES.map((r) => (
        <button key={r} className={`btn btn-sm ${r === days ? "btn-primary" : ""}`} aria-pressed={r === days} onClick={() => setDays(r)}>
          {r} days
        </button>
      ))}
    </div>
  );

  const error = overview.error ?? series.error ?? leads.error;
  if (error) return <><PageHeader eyebrow="Business" title="Analytics" actions={picker} /><ErrorState message={error} onRetry={() => { void overview.reload(); void series.reload(); void leads.reload(); }} /></>;
  if (!overview.data || !series.data || !leads.data) return <><PageHeader eyebrow="Business" title="Analytics" actions={picker} /><LoadingBlock /></>;

  const o = overview.data;
  const points = series.data;
  const temps = (["hot", "warm", "cold"] as const).map((t) => ({ name: humanize(t), value: leads.data!.by_temperature[t] ?? 0 }));
  const statuses = Object.entries(leads.data.by_status).map(([k, v]) => ({ name: humanize(k), value: v }));

  return (
    <>
      <PageHeader eyebrow="Business" title="Analytics" description={`${o.range.from} to ${o.range.to}`} actions={picker} />
      <div className="stats">
        <StatCard label="Conversations" value={formatNumber(o.conversations.total)} hint={`${o.conversations.resolved} resolved`} />
        <StatCard label="Handoff rate" value={percent(o.conversations.handoff_rate)} hint={`${o.conversations.escalated} handed to humans`} />
        <StatCard label="Lead conversion" value={percent(o.leads.conversion_rate)} hint={`${o.leads.qualified} qualified`} />
        <StatCard label="AI confidence" value={percent(o.ai.avg_confidence)} hint={`${o.ai.low_confidence_replies} low-confidence replies`} />
        <StatCard label="AI latency" value={`${formatNumber(o.ai.avg_latency_ms)} ms`} hint={`Error rate ${percent(o.ai.error_rate)}`} />
      </div>
      <div className="grid-2">
        <DailyChart title="Conversations" data={points} dataKey="conversations" kind="line" />
        <DailyChart title="AI replies" data={points} dataKey="ai_messages" kind="line" />
        <DailyChart title="New leads" data={points} dataKey="leads" kind="bar" />
        <DailyChart title="Handoffs" data={points} dataKey="handoffs" kind="bar" />
      </div>
      <div className="grid-2">
        <Card title="Leads by temperature">
          <div style={{ height: 160 }} role="img" aria-label="Leads by temperature">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={temps} layout="vertical" margin={{ top: 0, right: 24, left: 8, bottom: 0 }}>
                <XAxis type="number" hide allowDecimals={false} />
                <YAxis type="category" dataKey="name" tick={AXIS} axisLine={false} tickLine={false} width={48} />
                <Tooltip cursor={{ fill: "#f4f4f4" }} contentStyle={{ border: "1px solid #e5e5e5", borderRadius: 6, fontSize: 12 }} />
                <Bar dataKey="value" name="Leads" fill={INK} radius={[0, 4, 4, 0]} maxBarSize={18} label={{ position: "right", fontSize: 12, fill: "#111" }} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="AI usage">
          <dl className="kv">
            <dt>Prompt tokens</dt><dd>{formatNumber(o.ai.prompt_tokens)}</dd>
            <dt>Completion tokens</dt><dd>{formatNumber(o.ai.completion_tokens)}</dd>
            <dt>Estimated cost</dt><dd>{o.ai.cost_usd === null ? "Not reported" : `$${o.ai.cost_usd.toFixed(4)}`}</dd>
            <dt>Human replies</dt><dd>{formatNumber(o.ai.human_replies)}</dd>
            {statuses.map((s) => <Fragment key={s.name}><dt>Leads {s.name.toLowerCase()}</dt><dd>{s.value}</dd></Fragment>)}
          </dl>
        </Card>
      </div>
      <div>
        <button className="btn btn-sm btn-ghost" onClick={() => setShowTable((v) => !v)} aria-expanded={showTable}>
          {showTable ? "Hide daily table" : "Show daily table"}
        </button>
      </div>
      {showTable && (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th>Day</th><th>Conversations</th><th>AI replies</th><th>Leads</th><th>Handoffs</th></tr></thead>
            <tbody>
              {points.map((p) => <tr key={p.day}><td>{p.day}</td><td>{p.conversations}</td><td>{p.ai_messages}</td><td>{p.leads}</td><td>{p.handoffs}</td></tr>)}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
