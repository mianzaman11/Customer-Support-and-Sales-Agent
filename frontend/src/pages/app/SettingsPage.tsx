import { useEffect, useState, type FormEvent } from "react";
import { errorMessage } from "../../api/client";
import { authApi, orgApi } from "../../api/endpoints";
import { Card, Field, PageHeader } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { passwordSchema } from "../auth/passwordRules";

export default function SettingsPage() {
  const { user, currentOrg, can, refresh } = useAuth();
  const orgId = currentOrg!.organization_id;
  const canEditOrg = can("admin");
  const toast = useToast();
  const org = useAsync(() => orgApi.get(orgId), [orgId]);
  const [orgForm, setOrgForm] = useState({ name: "", website: "" });
  const [pw, setPw] = useState({ current: "", next: "" });
  const [pwError, setPwError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (org.data) setOrgForm({ name: org.data.name, website: org.data.website ?? "" }); }, [org.data]);

  const saveOrg = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      org.setData(await orgApi.update(orgId, { name: orgForm.name.trim(), website: orgForm.website.trim() || null }));
      await refresh();
      toast("Organization saved.", "success");
    } catch (err) { toast(errorMessage(err), "error"); } finally { setBusy(false); }
  };

  const changePassword = async (e: FormEvent) => {
    e.preventDefault();
    const check = passwordSchema.safeParse(pw.next);
    if (!check.success) { setPwError(check.error.issues[0].message); return; }
    setPwError(null);
    setBusy(true);
    try {
      await authApi.changePassword(pw.current, pw.next);
      setPw({ current: "", next: "" });
      toast("Password changed. Other devices were signed out.", "success");
    } catch (err) { setPwError(errorMessage(err)); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader eyebrow="Business" title="Settings" />
      <div className="grid-2">
        <Card title="Organization">
          <form className="stack" onSubmit={saveOrg}>
            <fieldset disabled={!canEditOrg || busy} className="stack" style={{ border: 0, padding: 0, margin: 0 }}>
              <Field label="Name" htmlFor="org-name">
                <input id="org-name" className="input" required minLength={2} maxLength={200} value={orgForm.name}
                       onChange={(e) => setOrgForm((f) => ({ ...f, name: e.target.value }))} />
              </Field>
              <Field label="Website" htmlFor="org-website">
                <input id="org-website" className="input" type="url" placeholder="https://example.com" value={orgForm.website}
                       onChange={(e) => setOrgForm((f) => ({ ...f, website: e.target.value }))} />
              </Field>
              {canEditOrg && <div><button className="btn btn-primary btn-sm">Save</button></div>}
            </fieldset>
          </form>
        </Card>
        <Card title="Your account">
          <div className="stack">
            <dl className="kv">
              <dt>Name</dt><dd>{user?.full_name}</dd>
              <dt>Email</dt><dd>{user?.email} {user?.is_verified ? "" : <span className="faint">(not verified)</span>}</dd>
            </dl>
            <form className="stack" onSubmit={changePassword}>
              {pwError && <div className="form-error" role="alert">{pwError}</div>}
              <Field label="Current password" htmlFor="pw-current">
                <input id="pw-current" className="input" type="password" autoComplete="current-password" required value={pw.current}
                       onChange={(e) => setPw((p) => ({ ...p, current: e.target.value }))} />
              </Field>
              <Field label="New password" htmlFor="pw-next" hint="At least 8 characters, with a letter and a number.">
                <input id="pw-next" className="input" type="password" autoComplete="new-password" required value={pw.next}
                       onChange={(e) => setPw((p) => ({ ...p, next: e.target.value }))} />
              </Field>
              <div><button className="btn btn-sm" disabled={busy}>Change password</button></div>
            </form>
          </div>
        </Card>
      </div>
    </>
  );
}
