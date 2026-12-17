import { Link, NavLink, Outlet } from "react-router-dom";
import { BrandMark } from "../ui";

export default function PublicLayout() {
  return (
    <div className="public">
      <header className="public-header">
        <div className="container row-between">
          <Link to="/" className="brand"><BrandMark />Support Agent</Link>
          <nav className="row public-nav">
            <NavLink to="/features" className="hide-sm">Features</NavLink>
            <NavLink to="/pricing" className="hide-sm">Pricing</NavLink>
            <NavLink to="/login">Log in</NavLink>
            <Link to="/register" className="btn btn-primary btn-sm">Start free</Link>
          </nav>
        </div>
      </header>
      <main><Outlet /></main>
      <footer className="public-footer">
        <div className="container row-between">
          <Link to="/" className="brand"><BrandMark />Support Agent</Link>
          <span className="eyebrow">Answers from your documents · Leads for your team · © {new Date().getFullYear()}</span>
        </div>
      </footer>
    </div>
  );
}
