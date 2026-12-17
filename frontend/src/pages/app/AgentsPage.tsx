import { Link, useNavigate } from "react-router-dom";
import { agentApi } from "../../api/endpoints";
import { Badge, DataTable, EmptyState, ErrorState, LoadingBlock, PageHeader } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate, humanize } from "../../lib/format";

export default function AgentsPage() {
  const { currentOrg, can } = useAuth();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useAsync(agentApi.list, [currentOrg?.organization_id]);
  const create = can("admin") ? <Link to="/app/agents/new" className="btn btn-primary">New agent</Link> : undefined;

  return (
    <>
      <PageHeader eyebrow="Build" title="Agents" description="Each agent has its own voice, documents and website chat." actions={create} />
      {loading && !data && <LoadingBlock />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {data && data.length === 0 && <EmptyState title="No agents yet" body="Pick a template (support, sales, online store or bookings), name it, and it is ready to answer from your documents." action={create} />}
      {data && data.length > 0 && (
        <div className="card">
          <DataTable rows={data} onRowClick={(a) => navigate(`/app/agents/${a.id}`)} columns={[
            { key: "name", header: "Name", render: (a) => <strong>{a.name}</strong> },
            { key: "business", header: "Business", render: (a) => a.business_name },
            { key: "tone", header: "Tone", render: (a) => humanize(a.tone) },
            { key: "kb", header: "Knowledge bases", render: (a) => a.knowledge_base_ids.length },
            { key: "status", header: "Status", render: (a) => <Badge value={a.is_active ? "active" : "inactive"} label={a.is_active ? "Active" : "Paused"} /> },
            { key: "created", header: "Created", render: (a) => formatDate(a.created_at) },
          ]} />
        </div>
      )}
    </>
  );
}
