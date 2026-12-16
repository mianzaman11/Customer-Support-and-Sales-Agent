import { Link } from "react-router-dom";

const FEATURES = [
  ["Answers from your documents", "Upload PDF, Word, text or Markdown files. The agent only answers from what you uploaded and cites the source. If the answer is not there, it says so instead of guessing."],
  ["Lead detection", "Buying signals such as budget, quantity, timeline and contact details are pulled from the conversation and turned into a score you can read and explain."],
  ["Human handoff", "Customers can ask for a person. Low-confidence answers, sensitive keywords and repeated misses also hand the chat to your team, and the AI stays quiet until you switch it back on."],
  ["Website widget", "One script tag adds the chat to your site. Each agent has its own public key and an allowlist of websites that may use it."],
  ["Team roles", "Owners, admins, support agents and viewers each see and do only what their role allows. Every organization's data is kept apart at the database level."],
  ["Analytics", "Conversations, handoffs, lead quality, AI latency and token cost per day, so you can see what the agent is doing for you."],
];

export default function FeaturesPage() {
  return (
    <div className="container">
      <div className="section-title">
        <h1>What the agent does</h1>
        <p className="muted hero-sub">A support agent and a sales assistant in one, grounded in your own content.</p>
      </div>
      <div className="feature-list">
        {FEATURES.map(([title, body]) => (
          <div key={title}>
            <h3>{title}</h3>
            <p className="muted">{body}</p>
          </div>
        ))}
      </div>
      <div className="row" style={{ paddingBottom: 96 }}>
        <Link to="/register" className="btn btn-primary">Start free</Link>
        <Link to="/pricing" className="btn">See pricing</Link>
      </div>
    </div>
  );
}
