import { Link } from "react-router-dom";
import { billingApi } from "../../api/endpoints";
import { ErrorState, LoadingBlock } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { planFeatures } from "../../lib/plans";

export default function PricingPage() {
  const { data: plans, error, loading, reload } = useAsync(billingApi.plans, []);
  return (
    <div className="container">
      <div className="section-title">
        <h1>Pricing</h1>
        <p className="muted">Start on the free plan. Upgrade when you need more.</p>
      </div>
      {loading && <LoadingBlock />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {plans && (
        <div className="pricing">
          {plans.map((p) => (
            <div key={p.code} className="plan">
              <h3>{p.name}</h3>
              <div><span className="plan-price">${p.price_usd_month}</span> <span className="muted">/ month</span></div>
              <p className="muted">{p.description}</p>
              <ul>{planFeatures(p.limits).map((f) => <li key={f}>{f}</li>)}</ul>
              <Link to="/register" className={`btn ${p.code === "free" ? "" : "btn-primary"}`} style={{ marginTop: "auto" }}>
                {p.code === "free" ? "Start free" : `Choose ${p.name}`}
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
