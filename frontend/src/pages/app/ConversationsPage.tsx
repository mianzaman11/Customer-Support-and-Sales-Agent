import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { agentApi, conversationApi } from "../../api/endpoints";
import { Badge, DataTable, EmptyState, ErrorState, LoadingBlock, PageHeader, Pagination } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useAsync, useDebounced, useInterval } from "../../hooks/useAsync";
import { humanize, timeAgo } from "../../lib/format";

const STATUSES = ["open", "pending_handoff", "human_active", "resolved", "closed"];
const LIMIT = 20;

export default function ConversationsPage() {
  const { currentOrg } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "";
  const agentId = params.get("agent") ?? "";
  const mine = params.get("mine") === "1";
  const [search, setSearch] = useState("");
  const debounced = useDebounced(search);
  const [offset, setOffset] = useState(0);
  const agents = useAsync(agentApi.list, [currentOrg?.organization_id]);

  useEffect(() => setOffset(0), [status, agentId, mine, debounced]);

  const list = useAsync(() => conversationApi.list({
    status, agent_id: agentId, assigned_to_me: mine || undefined, search: debounced, limit: LIMIT, offset,
  }), [currentOrg?.organization_id, status, agentId, mine, debounced, offset]);
  useInterval(() => void list.reload(), 15000, true);

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    setParams(next, { replace: true });
  };
  const agentName = (id: string) => agents.data?.find((a) => a.id === id)?.name ?? "—";

  return (
    <>
      <PageHeader eyebrow="Inbox" title="Conversations" description="Every chat from your website and from test chats." />
      <div className="toolbar">
        <select className="select" aria-label="Status" value={status} onChange={(e) => update("status", e.target.value)}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </select>
        <select className="select" aria-label="Agent" value={agentId} onChange={(e) => update("agent", e.target.value)}>
          <option value="">All agents</option>
          {agents.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <input className="input" placeholder="Search messages" aria-label="Search messages" value={search} onChange={(e) => setSearch(e.target.value)} />
        <label className="checkbox"><input type="checkbox" checked={mine} onChange={(e) => update("mine", e.target.checked ? "1" : "")} /> Assigned to me</label>
      </div>
      {list.loading && !list.data && <LoadingBlock />}
      {list.error && <ErrorState message={list.error} onRetry={list.reload} />}
      {list.data && list.data.items.length === 0 && <EmptyState title="No conversations" body="Conversations appear here when customers chat with an agent." />}
      {list.data && list.data.items.length > 0 && (
        <div className="card">
          <DataTable rows={list.data.items} onRowClick={(c) => navigate(`/app/conversations/${c.id}`)} columns={[
            { key: "preview", header: "Last message", render: (c) => <span className="truncate">{c.last_message_preview ?? "—"}</span> },
            { key: "status", header: "Status", render: (c) => <Badge value={c.status} /> },
            { key: "agent", header: "Agent", render: (c) => agentName(c.agent_id) },
            { key: "lead", header: "Lead", render: (c) => (c.lead_temperature ? <Badge value={c.lead_temperature} /> : <span className="faint">—</span>) },
            { key: "channel", header: "Channel", render: (c) => humanize(c.channel) },
            { key: "messages", header: "Messages", render: (c) => c.message_count },
            { key: "last", header: "Last activity", render: (c) => timeAgo(c.last_message_at ?? c.created_at) },
          ]} />
          <Pagination total={list.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
        </div>
      )}
    </>
  );
}
