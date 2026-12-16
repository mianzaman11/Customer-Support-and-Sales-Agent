import type { ReactNode } from "react";
import { Link } from "react-router-dom";

export default function AuthShell({ title, subtitle, children, footer }: {
  title: string; subtitle?: string; children: ReactNode; footer?: ReactNode;
}) {
  return (
    <div className="center-page">
      <div className="auth-card">
        <Link to="/" className="brand">Support Agent</Link>
        <div className="stack-sm">
          <h1>{title}</h1>
          {subtitle && <p className="muted">{subtitle}</p>}
        </div>
        {children}
        {footer && <div className="auth-links muted">{footer}</div>}
      </div>
    </div>
  );
}
