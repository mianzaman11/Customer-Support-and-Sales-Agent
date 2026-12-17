import { Link, useNavigate } from "react-router-dom";
import { agentApi, analyticsApi, kbApi } from "../../api/endpoints";
import { Badge, Card, ErrorState, LoadingBlock, PageHeader, StatCard, UsageBar } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useAsync } from "../../hooks/useAsync";
import { formatNumber, humanize, percent, timeAgo } from "../../lib/format";

export default function OverviewPage() {
  const { currentOrg, can } = useAuth();
  const orgId = currentOrg?.organization_id;
  const navigate = useNavigate();
  const overview = useAsync(() => analyticsApi.overview(), [orgId]);
  const agents = useAsync(agentApi.list, [orgId]);
  const docs = useAsync(() => kbApi.documents({ limit: 1 }), [orgId]);

  if (overview.loading && !overview.data) return <LoadingBlock />;
  if (overview.error) return <ErrorState message={overview.error} onRetry={overview.reload} />;
  const o = overview.data!;

  return (
    <>
      <PageHeader eyebrow="Inbox / Overview" title={`Good to see you.`}
                  description={`The last 30 days at ${currentOrg?.organization_name}.`} />
      {agents.data && docs.data && (agents.data.length === 0 || docs.data.total === 0 || o.conversations.total === 0) && (
        <GettingStarted hasDocs={docs.data.total > 0} hasAgent={agents.data.length > 0}
                        hasChat={o.conversations.total > 0} firstAgentId={agents.data[0]?.id} canBuild={can("admin")} />
      )}
      <div className="stats">
        <StatCard label="Conversations" value={formatNumber(o.conversations.total)} hint={`${o.conversations.active} active now`} />
        <StatCard label="Waiting for a human" value={o.conversations.pending_handoff} hint={`Handoff rate ${percent(o.conversations.handoff_rate)}`} />
        <StatCard label="Leads" value={formatNumber(o.leads.total)} hint={`${o.leads.hot} hot`} />
        <StatCard label="Avg lead score" value={o.leads.average_score} />
        <StatCard label="AI replies" value={formatNumber(o.ai.replies)} hint={`${o.ai.avg_latency_ms} ms average`} />
      </div>
      <div className="grid-2">
        <Card title="Recent conversations" className="flush">
          {o.recent_activity.length === 0 ? <p className="muted" style={{ padding: 16 }}>No conversations yet.</p> : (
            <table className="table">
              <tbody>
                {o.recent_activity.map((r) => (
                  <tr key={r.conversation_id} className="clickable" onClick={() => navigate(`/app/conversations/${r.conversation_id}`)}>
                    <td><Badge value={r.status} /></td>
                    <td className="muted">{humanize(r.channel)}</td>
                    <td>{r.lead_temperature ? <Badge value={r.lead_temperature} /> : <span className="faint">—</span>}</td>
                    <td className="muted">{timeAgo(r.last_message_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <Card title={`Usage this month · ${humanize(o.usage.plan)} plan`}>
          <div className="stack">
            <UsageBar label="Conversations" used={o.usage.conversations_this_month} limit={o.usage.conversations_limit} />
            <UsageBar label="AI replies" used={o.usage.ai_messages_this_month} limit={o.usage.ai_messages_limit} />
            {can("admin") && <Link to="/app/billing" className="muted">Manage plan</Link>}
          </div>
        </Card>
      </div>
    </>
  );
}

function GettingStarted({ hasDocs, hasAgent, hasChat, firstAgentId, canBuild }: {
  hasDocs: boolean; hasAgent: boolean; hasChat: boolean; firstAgentId?: string; canBuild: boolean;
}) {
  const steps = [
    { done: hasDocs, title: "Upload your documents", hint: "FAQ, price list, policies. The agent answers only from these.",
      to: "/app/knowledge", cta: "Upload" },
    { done: hasAgent, title: "Create an agent", hint: "Pick a template and give it a name. Takes a minute.",
      to: "/app/agents/new", cta: "Create" },
    { done: hasChat, title: "Ask it a question", hint: "Use the test chat on the agent's page to see real answers.",
      to: firstAgentId ? `/app/agents/${firstAgentId}` : "/app/agents", cta: "Test" },
    { done: false, title: "Put it on your website", hint: "Copy the one-line snippet from the agent's page.",
      to: firstAgentId ? `/app/agents/${firstAgentId}` : "/app/agents", cta: "Get snippet" },
  ];
  const next = steps.findIndex((s) => !s.done);
  return (
    <section className="panel">
      <div className="panel-head">
        <span className="eyebrow">Getting started · {steps.filter((s) => s.done).length} of {steps.length} done</span>
        <h3>Four steps to a working agent</h3>
      </div>
      <ol className="checklist">
        {steps.map((s, i) => (
          <li key={s.title} className={s.done ? "done" : ""}>
            <span className="checklist-text"><strong>{s.title}</strong><span>{s.hint}</span></span>
            {!s.done && canBuild && (
              <Link to={s.to} className={`btn btn-sm ${i === next ? "btn-primary" : ""}`}>{s.cta}</Link>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
