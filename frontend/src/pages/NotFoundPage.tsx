import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <div className="center-page">
      <div className="stack-sm" style={{ textAlign: "center" }}>
        <h2>Page not found</h2>
        <p className="muted">The page you asked for does not exist.</p>
        <Link to="/" className="btn">Go home</Link>
      </div>
    </div>
  );
}
