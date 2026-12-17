import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { errorMessage } from "../../api/client";
import { billingApi } from "../../api/endpoints";
import { Card, PageHeader } from "../../components/ui";
import { useToast } from "../../context/ToastContext";

/**
 * Stands in for a hosted payment page while PAYMENT_PROVIDER=test.
 * Confirming sends a signed webhook through the same code path a real provider would use.
 */
export default function TestCheckoutPage() {
  const [params] = useSearchParams();
  const session = params.get("session") ?? "";
  const plan = params.get("plan") ?? "";
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pay = async () => {
    setBusy(true);
    setError(null);
    try {
      await billingApi.completeTestCheckout(session, plan);
      toast("Payment confirmed. Your plan is active.", "success");
      navigate("/app/billing");
    } catch (e) { setError(errorMessage(e)); setBusy(false); }
  };

  return (
    <>
      <PageHeader eyebrow="Business / Billing" title="Test checkout" description="No real card is charged. This page only exists in test mode." />
      <Card>
        <div className="stack">
          {error && <div className="form-error" role="alert">{error}</div>}
          <p>Session <code>{session || "missing"}</code>{plan && <> for the <strong>{plan}</strong> plan</>}.</p>
          <div className="row">
            <button className="btn btn-primary" disabled={busy || !session || !plan} onClick={pay}>{busy ? "Confirming…" : "Confirm test payment"}</button>
            <Link to="/app/billing" className="btn btn-ghost">Cancel</Link>
          </div>
        </div>
      </Card>
    </>
  );
}
