import { Link, useNavigate } from "react-router-dom";
import { agentApi, analyticsApi } from "../../api/endpoints";
import { Badge, Card, EmptyState, ErrorState, LoadingBlock, PageHeader, StatCard, UsageBar } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useAsync } from "../../hooks/useAsync";
import { formatNumber, humanize, percent, timeAgo } from "../../lib/format";

export default function OverviewPage() {
  const { currentOrg, can } = useAuth();
  const orgId = currentOrg?.organization_id;
  const navigate = useNavigate();
  const overview = useAsync(() => analyticsApi.overview(), [orgId]);
  const agents = useAsync(agentApi.list, [orgId]);

  if (overview.loading && !overview.data) return <LoadingBlock />;
  if (overview.error) return <ErrorState message={overview.error} onRetry={overview.reload} />;
  const o = overview.data!;

  return (
    <>
      <PageHeader title="Overview" description={`Last 30 days in ${currentOrg?.organization_name}`} />
      {agents.data && agents.data.length === 0 && (
        <EmptyState title="Set up your first agent"
                    body="Upload a few documents to a knowledge base, then create an agent that answers from them."
                    action={can("admin") ? <div className="row">
                      <Link to="/app/knowledge" className="btn">Upload documents</Link>
                      <Link to="/app/agents/new" className="btn btn-primary">Create agent</Link>
                    </div> : undefined} />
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
