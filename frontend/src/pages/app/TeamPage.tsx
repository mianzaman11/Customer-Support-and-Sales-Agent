import { useState, type FormEvent } from "react";
import { errorMessage } from "../../api/client";
import { orgApi } from "../../api/endpoints";
import type { Role } from "../../api/types";
import { Card, DataTable, ErrorState, Field, LoadingBlock, PageHeader } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate, ROLE_LABELS } from "../../lib/format";

const ROLES: Role[] = ["owner", "admin", "support_agent", "viewer"];

export default function TeamPage() {
  const { user, currentOrg, can } = useAuth();
  const orgId = currentOrg!.organization_id;
  const canManage = can("admin");
  const isOwner = can("owner");
  const toast = useToast();
  const members = useAsync(() => orgApi.members(orgId), [orgId]);
  const invites = useAsync(() => (canManage ? orgApi.invitations(orgId) : Promise.resolve([])), [orgId, canManage]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("support_agent");
  const [busy, setBusy] = useState(false);

  const act = async (fn: () => Promise<unknown>, done: string) => {
    try { await fn(); toast(done, "success"); void members.reload(); void invites.reload(); } catch (e) { toast(errorMessage(e), "error"); }
  };

  const invite = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    await act(async () => { await orgApi.invite(orgId, email.trim(), role); setEmail(""); }, `Invitation sent to ${email.trim()}.`);
    setBusy(false);
  };

  // Admins may not grant or change the owner role; only owners can.
  const assignable = ROLES.filter((r) => isOwner || r !== "owner");

  return (
    <>
      <PageHeader eyebrow="Business" title="Team" description="People who can see and work in this organization." />
      {members.loading && !members.data && <LoadingBlock />}
      {members.error && <ErrorState message={members.error} onRetry={members.reload} />}
      {members.data && (
        <div className="card">
          <DataTable rows={members.data} columns={[
            { key: "name", header: "Name", render: (m) => <div><strong>{m.full_name}</strong>{m.user_id === user?.id && <span className="faint"> (you)</span>}<div className="faint">{m.email}</div></div> },
            { key: "role", header: "Role", render: (m) => (canManage && m.user_id !== user?.id && (isOwner || m.role !== "owner")) ? (
              <select className="select" aria-label={`Role for ${m.full_name}`} value={m.role}
                      onChange={(e) => act(() => orgApi.updateMember(orgId, m.id, e.target.value), "Role updated.")}>
                {assignable.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
              </select>
            ) : ROLE_LABELS[m.role] },
            { key: "joined", header: "Joined", render: (m) => formatDate(m.joined_at) },
            { key: "actions", header: "", render: (m) => canManage && m.user_id !== user?.id && (isOwner || m.role !== "owner") ? (
              <button className="btn btn-sm btn-ghost" onClick={() => act(() => orgApi.removeMember(orgId, m.id), `${m.full_name} removed.`)}>Remove</button>
            ) : null },
          ]} />
        </div>
      )}
      {canManage && (
        <div className="grid-2">
          <Card title="Invite someone">
            <form className="stack" onSubmit={invite}>
              <Field label="Email" htmlFor="invite-email">
                <input id="invite-email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              </Field>
              <Field label="Role" htmlFor="invite-role">
                <select id="invite-role" className="select" value={role} onChange={(e) => setRole(e.target.value as Role)}>
                  {assignable.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                </select>
              </Field>
              <div><button className="btn btn-primary" disabled={busy}>{busy ? "Sending…" : "Send invitation"}</button></div>
            </form>
          </Card>
          <Card title="Pending invitations">
            {invites.data?.length === 0 && <p className="faint">None.</p>}
            <ul className="list-plain">
              {invites.data?.map((i) => (
                <li key={i.id} className="row-between">
                  <span>{i.email} <span className="faint">· {ROLE_LABELS[i.role]} · expires {formatDate(i.expires_at)}</span></span>
                  <button className="btn btn-sm btn-ghost" onClick={() => act(() => orgApi.revokeInvitation(orgId, i.id), "Invitation revoked.")}>Revoke</button>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </>
  );
}
