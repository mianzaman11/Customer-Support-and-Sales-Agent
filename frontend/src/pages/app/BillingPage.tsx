import { useState } from "react";
import { errorMessage } from "../../api/client";
import { billingApi } from "../../api/endpoints";
import { Badge, Card, ErrorState, LoadingBlock, Modal, PageHeader, UsageBar } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { formatDate } from "../../lib/format";
import { planFeatures } from "../../lib/plans";

export default function BillingPage() {
  const { currentOrg, can } = useAuth();
  const isOwner = can("owner");
  const toast = useToast();
  const sub = useAsync(billingApi.subscription, [currentOrg?.organization_id]);
  const plans = useAsync(billingApi.plans, []);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);

  const choose = async (plan: string) => {
    setBusy(plan);
    try {
      const { checkout_url } = await billingApi.checkout(plan);
      window.location.assign(checkout_url);
    } catch (e) { toast(errorMessage(e), "error"); setBusy(null); }
  };

  const cancel = async () => {
    setConfirmCancel(false);
    try { await billingApi.cancel(); toast("Your plan will end at the close of this billing period.", "success"); void sub.reload(); }
    catch (e) { toast(errorMessage(e), "error"); }
  };

  if (sub.loading && !sub.data) return <LoadingBlock />;
  if (sub.error) return <ErrorState message={sub.error} onRetry={sub.reload} />;
  const s = sub.data!;
  const l = s.plan.limits;
  const storageMb = Math.round((s.usage.storage_bytes / 1024 / 1024) * 10) / 10;

  return (
    <>
      <PageHeader eyebrow="Business" title="Billing" description={isOwner ? "Change your plan or cancel at any time." : "Only the owner can change the plan."} />
      <div className="grid-2">
        <Card title="Current plan">
          <div className="stack">
            <div className="row"><h2>{s.plan.name}</h2><Badge value={s.status} /></div>
            <p className="muted">
              {s.plan.price_usd_month === 0 ? "Free forever." : `$${s.plan.price_usd_month} per month.`}
              {s.current_period_end && ` ${s.cancel_at_period_end ? "Ends" : "Renews"} on ${formatDate(s.current_period_end)}.`}
            </p>
            {isOwner && s.plan.code !== "free" && !s.cancel_at_period_end && (
              <div><button className="btn btn-sm btn-ghost" onClick={() => setConfirmCancel(true)}>Cancel plan</button></div>
            )}
          </div>
        </Card>
        <Card title="Usage">
          <div className="stack">
            <UsageBar label="Conversations this month" used={s.usage.conversations_this_month} limit={l.monthly_conversations} />
            <UsageBar label="AI replies this month" used={s.usage.ai_messages_this_month} limit={l.monthly_ai_messages} />
            <UsageBar label="Agents" used={s.usage.agents} limit={l.agents} />
            <UsageBar label="Documents" used={s.usage.documents} limit={l.documents} />
            <UsageBar label="Storage (MB)" used={storageMb} limit={l.storage_mb} />
            <UsageBar label="Team members" used={s.usage.team_members} limit={l.team_members} />
          </div>
        </Card>
      </div>
      {plans.data && (
        <div className="pricing" style={{ padding: 0 }}>
          {plans.data.map((p) => (
            <div key={p.code} className={`plan ${p.code === s.plan.code ? "current" : ""}`}>
              <h3>{p.name}</h3>
              <div><span className="plan-price">${p.price_usd_month}</span> <span className="muted">/ month</span></div>
              <ul>{planFeatures(p.limits).map((f) => <li key={f}>{f}</li>)}</ul>
              <div style={{ marginTop: "auto" }}>
                {p.code === s.plan.code ? <span className="muted">Current plan</span>
                  : p.code !== "free" && isOwner ? (
                    <button className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => choose(p.code)}>
                      {busy === p.code ? "Opening checkout…" : `Switch to ${p.name}`}
                    </button>
                  ) : null}
              </div>
            </div>
          ))}
        </div>
      )}
      <Modal title="Cancel your plan?" open={confirmCancel} onClose={() => setConfirmCancel(false)}
             footer={<><button className="btn" onClick={() => setConfirmCancel(false)}>Keep plan</button><button className="btn btn-primary" onClick={cancel}>Cancel plan</button></>}>
        <p>You keep the current limits until the end of the billing period, then move to the Free plan.</p>
      </Modal>
    </>
  );
}
