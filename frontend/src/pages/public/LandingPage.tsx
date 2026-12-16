import { Link } from "react-router-dom";

export default function LandingPage() {
  return (
    <section className="hero container">
      <h1>An AI agent that answers customers from your own documents.</h1>
      <p className="muted hero-sub">
        Upload your product sheets, policies and FAQs. The agent replies on your website, flags buyers,
        collects contact details and hands hard conversations to your team.
      </p>
      <div className="row">
        <Link to="/register" className="btn btn-primary">Create an agent</Link>
        <Link to="/features" className="btn">See how it works</Link>
      </div>
    </section>
  );
}
