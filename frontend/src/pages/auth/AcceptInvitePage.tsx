import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { orgApi } from "../../api/endpoints";
import { LoadingBlock } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import AuthShell from "./AuthShell";

export default function AcceptInvitePage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { user, loading, refresh, switchOrg } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const here = `/accept-invite?token=${encodeURIComponent(token)}`;

  const accept = async () => {
    setBusy(true);
    setError(null);
    try {
      const org = await orgApi.acceptInvitation(token);
      await refresh();
      switchOrg(org.id);
      navigate("/app", { replace: true });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <div className="center-page"><LoadingBlock /></div>;

  return (
    <AuthShell title="Join your team">
      {!token && <div className="form-error">This invitation link is missing its token.</div>}
      {token && !user && (
        <div className="stack">
          <p className="muted">Log in or create an account with the email address the invitation was sent to.</p>
          <div className="row">
            <Link className="btn btn-primary" to="/login" state={{ from: here }}>Log in</Link>
            <Link className="btn" to="/register">Create account</Link>
          </div>
        </div>
      )}
      {token && user && (
        <div className="stack">
          {error && <div className="form-error" role="alert">{error}</div>}
          <p className="muted">You are signed in as {user.email}.</p>
          <button className="btn btn-primary" onClick={accept} disabled={busy}>{busy ? "Joining…" : "Accept invitation"}</button>
        </div>
      )}
    </AuthShell>
  );
}
