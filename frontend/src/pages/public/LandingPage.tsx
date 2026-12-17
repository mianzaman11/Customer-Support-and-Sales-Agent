import { Link } from "react-router-dom";

const STEPS = [
  ["Upload what you already have", "Price lists, policies, FAQs, product sheets. PDF, Word, text or Markdown."],
  ["Pick a template, name your agent", "Support, sales, online store or bookings. Change anything later."],
  ["Paste one line on your site", "The chat appears on every page. Your team sees every conversation."],
];

export default function LandingPage() {
  return (
    <>
      <section className="dots">
        <div className="container hero">
          <div className="hero-copy">
            <span className="eyebrow">AI support &amp; sales agent</span>
            <h1>Answers your customers from <em>your own</em> documents.</h1>
            <p className="hero-sub">
              It cites where every answer comes from, refuses to make up prices, spots the people who are ready
              to buy, and hands the difficult conversations to a person.
            </p>
            <div className="row">
              <Link to="/register" className="btn btn-primary btn-lg"><span className="arrow">Create your agent</span></Link>
              <Link to="/features" className="btn btn-lg">How it works</Link>
            </div>
            <span className="hero-note">Free plan · No card · Set up in about five minutes</span>
          </div>
          <div className="demo" aria-label="Example conversation">
            <div className="demo-head">
              <span className="row" style={{ gap: 10 }}><span className="avatar" style={{ background: "var(--ink)", color: "#fff" }}>A</span>
                <span><strong>Acme Store</strong><br /><span className="eyebrow">Store assistant</span></span></span>
              <span className="eyebrow">Live</span>
            </div>
            <div className="demo-body">
              <div className="demo-msg them">Can I return the Aqua 300 if I already opened it?</div>
              <div className="demo-msg ai">
                Yes, within 30 days of delivery, as long as all parts are included and you have the receipt.
                Opened filters can't be returned for hygiene reasons. <span className="demo-cite">[1]</span>
              </div>
              <span className="demo-cite">Source 1 · returns-policy.pdf</span>
              <div className="demo-msg them">Ok. I need 40 of them for our office by Friday. Price?</div>
              <div className="demo-msg ai">
                For 25 units or more it's $189 each instead of $219 <span className="demo-cite">[2]</span>.
                Can I take your name and email so our team can confirm delivery by Friday?
              </div>
              <span className="demo-flag">● Hot lead · score 85</span>
            </div>
          </div>
        </div>
      </section>

      <section className="band">
        <div className="container">
          <span className="eyebrow">Three steps</span>
          <p className="big-statement" style={{ marginTop: 16 }}>Most questions are already answered somewhere in your files. <em>The agent finds the answer.</em></p>
          <div className="steps">
            {STEPS.map(([title, body], i) => (
              <div key={title} className="step">
                <span className="step-num">0{i + 1}</span>
                <h3>{title}</h3>
                <p>{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="container">
        <div className="cta-strip">
          <h2>Try it on your own documents.</h2>
          <div className="row">
            <Link to="/pricing" className="btn">See pricing</Link>
            <Link to="/register" className="btn btn-primary"><span className="arrow">Start free</span></Link>
          </div>
        </div>
      </section>
    </>
  );
}
