import { Link, NavLink, Outlet } from "react-router-dom";

export default function PublicLayout() {
  return (
    <div className="public">
      <header className="public-header">
        <div className="container row-between">
          <Link to="/" className="brand">Support Agent</Link>
          <nav className="row public-nav">
            <NavLink to="/features">Features</NavLink>
            <NavLink to="/pricing">Pricing</NavLink>
            <NavLink to="/login">Log in</NavLink>
            <Link to="/register" className="btn btn-primary btn-sm">Start free</Link>
          </nav>
        </div>
      </header>
      <main><Outlet /></main>
      <footer className="public-footer">
        <div className="container row-between faint">
          <span>© {new Date().getFullYear()} Support Agent</span>
          <span>Answers from your documents. Leads for your team.</span>
        </div>
      </footer>
    </div>
  );
}
