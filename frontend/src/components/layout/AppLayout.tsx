import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { authApi } from "../../api/endpoints";
import { errorMessage } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { ROLE_LABELS } from "../../lib/format";
import type { Role } from "../../api/types";
import { BrandMark } from "../ui";

interface NavItem { to: string; label: string; minRole: Role }

const NAV: { group: string; items: NavItem[] }[] = [
  { group: "Inbox", items: [
    { to: "/app", label: "Overview", minRole: "viewer" },
    { to: "/app/conversations", label: "Conversations", minRole: "viewer" },
    { to: "/app/leads", label: "Leads", minRole: "viewer" },
  ] },
  { group: "Build", items: [
    { to: "/app/agents", label: "Agents", minRole: "viewer" },
    { to: "/app/knowledge", label: "Knowledge base", minRole: "viewer" },
  ] },
  { group: "Business", items: [
    { to: "/app/analytics", label: "Analytics", minRole: "viewer" },
    { to: "/app/team", label: "Team", minRole: "viewer" },
    { to: "/app/billing", label: "Billing", minRole: "admin" },
    { to: "/app/settings", label: "Settings", minRole: "viewer" },
  ] },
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
        <Link to="/app" className="brand"><BrandMark />Support Agent</Link>
        {memberships.length > 0 && (
          <div className="org-switch">
            <label htmlFor="org-switch" className="visually-hidden">Organization</label>
            <select id="org-switch" className="select" value={currentOrg?.organization_id ?? ""}
                    onChange={(e) => { switchOrg(e.target.value); navigate("/app"); }}>
              {memberships.map((m) => (
                <option key={m.organization_id} value={m.organization_id}>{m.organization_name}</option>
              ))}
            </select>
          </div>
        )}
        <nav aria-label="Main" className="stack">
          {NAV.map((g) => {
            const items = g.items.filter((n) => can(n.minRole));
            if (!items.length) return null;
            return (
              <div key={g.group} className="nav-group">
                <span className="eyebrow">{g.group}</span>
                {items.map((n) => <NavLink key={n.to} to={n.to} end={n.to === "/app"}>{n.label}</NavLink>)}
              </div>
            );
          })}
        </nav>
        <div className="sidebar-footer">
          <span className="avatar" aria-hidden>{user?.full_name.trim()[0]?.toUpperCase() ?? "?"}</span>
          <span className="who">
            <strong title={user?.email}>{user?.full_name}</strong>
            <span>{currentOrg ? ROLE_LABELS[currentOrg.role] : ""}</span>
          </span>
          <button onClick={onLogout}>Log out</button>
        </div>
      </aside>
      <main className="app-main">
        <div className="app-content">
          {user && !user.is_verified && (
            <div className="banner">
              <span>Please verify your email address. The link is in your inbox.</span>
              <button className="btn btn-sm btn-ghost" onClick={resend}>Resend email</button>
            </div>
          )}
          {currentOrg ? <Outlet /> : <p className="muted">You are not a member of any organization yet.</p>}
        </div>
      </main>
    </div>
  );
}
