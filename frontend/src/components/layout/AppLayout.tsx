import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { authApi } from "../../api/endpoints";
import { errorMessage } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { ROLE_LABELS } from "../../lib/format";
import type { Role } from "../../api/types";

const NAV: { to: string; label: string; minRole: Role }[] = [
  { to: "/app", label: "Overview", minRole: "viewer" },
  { to: "/app/conversations", label: "Conversations", minRole: "viewer" },
  { to: "/app/leads", label: "Leads", minRole: "viewer" },
  { to: "/app/agents", label: "Agents", minRole: "viewer" },
  { to: "/app/knowledge", label: "Knowledge base", minRole: "viewer" },
  { to: "/app/analytics", label: "Analytics", minRole: "viewer" },
  { to: "/app/team", label: "Team", minRole: "viewer" },
  { to: "/app/billing", label: "Billing", minRole: "admin" },
  { to: "/app/settings", label: "Settings", minRole: "viewer" },
];

export default function AppLayout() {
  const { user, memberships, currentOrg, switchOrg, logout, can } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const onLogout = async () => {
    await logout();
    navigate("/login");
  };

  const resend = async () => {
    try {
      await authApi.resendVerification();
      toast("Verification email sent.", "success");
    } catch (e) {
      toast(errorMessage(e), "error");
    }
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link to="/app" className="brand">Support Agent</Link>
        {memberships.length > 0 && (
          <div className="field">
            <label htmlFor="org-switch" className="visually-hidden">Organization</label>
            <select id="org-switch" className="select" value={currentOrg?.organization_id ?? ""}
                    onChange={(e) => { switchOrg(e.target.value); navigate("/app"); }}>
              {memberships.map((m) => (
                <option key={m.organization_id} value={m.organization_id}>{m.organization_name}</option>
              ))}
            </select>
          </div>
        )}
        <nav aria-label="Main">
          {NAV.filter((n) => can(n.minRole)).map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/app"}>{n.label}</NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <span className="truncate">{user?.full_name}</span>
          <span className="faint">{currentOrg ? ROLE_LABELS[currentOrg.role] : ""}</span>
          <button className="btn btn-sm" onClick={onLogout}>Log out</button>
        </div>
      </aside>
      <main className="app-main">
        <div className="app-content">
          {user && !user.is_verified && (
            <div className="banner row-between">
              <span>Please verify your email address. Check your inbox for the link.</span>
              <button className="btn btn-sm btn-ghost" onClick={resend}>Resend email</button>
            </div>
          )}
          {currentOrg ? <Outlet /> : <p className="muted">You are not a member of any organization yet.</p>}
        </div>
      </main>
    </div>
  );
}
