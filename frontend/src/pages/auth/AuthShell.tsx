import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { BrandMark } from "../../components/ui";

export default function AuthShell({ title, subtitle, children, footer }: {
  title: string; subtitle?: string; children: ReactNode; footer?: ReactNode;
}) {
  return (
    <div className="auth-split">
      <aside className="auth-aside">
        <Link to="/" className="brand"><BrandMark />Support Agent</Link>
        <p className="auth-quote">It only says what your documents say. <em>Everything else goes to your team.</em></p>
        <span className="eyebrow">Grounded answers · Cited sources · Human handoff</span>
      </aside>
      <div className="auth-main">
        <div className="auth-card">
          <div className="stack-sm">
            <h1>{title}</h1>
            {subtitle && <p className="muted">{subtitle}</p>}
          </div>
          {children}
          {footer && <div className="auth-links">{footer}</div>}
        </div>
      </div>
    </div>
  );
}
