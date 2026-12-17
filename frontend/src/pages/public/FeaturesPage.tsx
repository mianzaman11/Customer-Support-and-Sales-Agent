import { Link } from "react-router-dom";

const FEATURES = [
  ["Answers from your documents", "Upload PDF, Word, text or Markdown files. The agent searches them by meaning and by exact words, quotes the specifics and cites the source. If something isn't there, it says so."],
  ["Never invents prices", "Any price or figure in a reply is checked against your documents. If it can't be found there, the reply is replaced with an offer to connect your team."],
  ["Spots buyers", "Budget, quantity, timeline and contact details are pulled from the conversation, checked against what the customer actually typed, and turned into a score you can read."],
  ["Hands over to people", "Customers can ask for a person. Sensitive words, repeated misses and low confidence also hand the chat over, and the AI stays quiet until you give it back."],
  ["One line on your site", "Each agent gets a script tag and a list of websites allowed to use it. The chat can't be styled out of shape by your site's CSS."],
  ["Built for a team", "Owners, admins, support agents and viewers each see what their role allows. Every company's data is kept apart, down to the database."],
];

export default function FeaturesPage() {
  return (
    <div className="container">
      <div className="section-title">
        <span className="eyebrow">Features</span>
        <h1>A support desk and a sales assistant, <em>grounded in your content.</em></h1>
      </div>
      <div className="feature-list">
        {FEATURES.map(([title, body], i) => (
          <div key={title}>
            <span className="feature-num">{String(i + 1).padStart(2, "0")}</span>
            <h3>{title}</h3>
            <p className="muted">{body}</p>
          </div>
        ))}
      </div>
      <div className="cta-strip">
        <h2>Ready when your documents are.</h2>
        <div className="row">
          <Link to="/pricing" className="btn">See pricing</Link>
          <Link to="/register" className="btn btn-primary"><span className="arrow">Start free</span></Link>
        </div>
      </div>
    </div>
  );
}
