import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { authApi } from "../../api/endpoints";
import { LoadingBlock } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import AuthShell from "./AuthShell";

export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { user, refresh } = useAuth();
  const [state, setState] = useState<"working" | "done" | "error">("working");
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    if (!token) { setState("error"); setError("This link is missing its token."); return; }
    authApi.verify(token)
      .then(async () => { setState("done"); await refresh(); })
      .catch((e) => { setState("error"); setError(errorMessage(e)); });
  }, [token, refresh]);

  return (
    <AuthShell title="Verify email" footer={<Link to={user ? "/app" : "/login"}>{user ? "Go to dashboard" : "Log in"}</Link>}>
      {state === "working" && <LoadingBlock label="Verifying…" />}
      {state === "done" && <p>Your email address is verified.</p>}
      {state === "error" && <div className="form-error" role="alert">{error}</div>}
    </AuthShell>
  );
}
