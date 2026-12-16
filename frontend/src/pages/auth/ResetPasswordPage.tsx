import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { authApi } from "../../api/endpoints";
import { Field } from "../../components/ui";
import AuthShell from "./AuthShell";
import { passwordSchema } from "./passwordRules";

export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const check = passwordSchema.safeParse(password);
    if (!check.success) { setError(check.error.issues[0].message); return; }
    setBusy(true);
    setError(null);
    try {
      await authApi.reset(token, password);
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (!token) {
    return <AuthShell title="Link not valid" footer={<Link to="/forgot-password">Request a new link</Link>}>
      <p className="muted">This reset link is missing its token.</p>
    </AuthShell>;
  }

  return (
    <AuthShell title="Choose a new password" footer={<Link to="/login">Back to log in</Link>}>
      {done ? (
        <p className="muted">Your password was changed and other sessions were signed out. <Link to="/login">Log in</Link>.</p>
      ) : (
        <form className="stack" onSubmit={submit}>
          {error && <div className="form-error" role="alert">{error}</div>}
          <Field label="New password" htmlFor="password" hint="At least 8 characters, with a letter and a number.">
            <input id="password" className="input" type="password" autoComplete="new-password" value={password}
                   onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save password"}</button>
        </form>
      )}
    </AuthShell>
  );
}
