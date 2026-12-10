import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";

const HEAD = "Know who needs help before they fall behind.";
const SUB = "Acadeno AI brings attendance, assessments, projects and LMS activity together, predicts who is drifting, scores placement readiness, and tells each student what to learn next.";

/** Types text out one character at a time (instantly when the visitor prefers reduced motion). */
function useTyped(text, speed, enabled) {
  const reduce = typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const [n, setN] = useState(reduce ? text.length : 0);
  useEffect(() => {
    if (reduce || !enabled) return undefined;
    let i = 0, timer;
    const tick = () => { i += 1; setN(i); if (i < text.length) timer = setTimeout(tick, speed); };
    timer = setTimeout(tick, 350);
    return () => clearTimeout(timer);
  }, [text, speed, enabled, reduce]);
  return [text.slice(0, n), n >= text.length];
}

function Typed({ as: Tag, full, typed, done }) {
  return (
    <Tag className="tw" aria-label={full}>
      <span className="tw-ghost" aria-hidden="true">{full}</span>
      <span className="tw-live" aria-hidden="true">{typed}{!done && <i className="caret" />}</span>
    </Tag>
  );
}

export default function Login() {
  const { login, completeSetup } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [setup, setSetup] = useState({ name: "", email: "", password: "", setup_code: "" });
  const [status, setStatus] = useState(null);
  const [demo, setDemo] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get("/auth/setup-status").then(setStatus).catch(() => setStatus({ needs_setup: false }));
    api.get("/auth/demo").then(setDemo).catch(() => {});
  }, []);

  const go = (u) => nav(u.role === "student" ? "/me" : "/", { replace: true });
  const run = async (fn) => {
    setBusy(true); setError("");
    try { go(await fn()); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const submit = (e, creds) => { e?.preventDefault(); run(() => login(creds?.email ?? email, creds?.password ?? password)); };

  const [headTyped, headDone] = useTyped(HEAD, 45, true);
  const [subTyped, subDone] = useTyped(SUB, 16, headDone);
  const copy = (
    <div className="login-copy">
      <div className="login-brand"><span className="lb-mark"><img src="/acadeno-icon.png" alt="" /></span><div><strong>Acadeno AI</strong><small>Student Success &amp; Career Intelligence</small></div></div>
      <Typed as="h1" full={HEAD} typed={headTyped} done={headDone} />
      <Typed as="p" full={SUB} typed={subTyped} done={subDone || !headDone} />
      <ol className={`flow ${subDone ? "in" : ""}`} aria-label="How it works"><li>Data</li><li>Analysis</li><li>Prediction</li><li>Recommendation</li><li>Action</li></ol>
    </div>
  );

  if (status?.needs_setup) {
    return (
      <div className="login">
        {copy}
        <form className="login-card" onSubmit={(e) => { e.preventDefault(); run(() => completeSetup(setup)); }}>
          <h2>Set up your institute</h2>
          <p className="muted">Welcome. Create the first program admin account. This screen disappears once it is done.</p>
          <label className="field"><span>Your name</span><input required value={setup.name} onChange={(e) => setSetup({ ...setup, name: e.target.value })} autoComplete="name" /></label>
          <label className="field"><span>E-mail</span><input required type="email" value={setup.email} onChange={(e) => setSetup({ ...setup, email: e.target.value })} autoComplete="username" /></label>
          <label className="field"><span>Password (at least 8 characters)</span><input required type="password" minLength={8} value={setup.password} onChange={(e) => setSetup({ ...setup, password: e.target.value })} autoComplete="new-password" /></label>
          {status.requires_code && <label className="field"><span>Setup code (from your server settings)</span><input required value={setup.setup_code} onChange={(e) => setSetup({ ...setup, setup_code: e.target.value })} autoComplete="off" /></label>}
          {error && <div className="state error" role="alert">{error}</div>}
          <button className="btn primary" disabled={busy}>{busy ? "Creating…" : "Create admin account"}</button>
        </form>
      </div>
    );
  }

  return (
    <div className="login">
      {copy}
      <form className="login-card" onSubmit={submit}>
        <div className="card-brand"><img src="/acadeno-icon.png" alt="" /><div><strong>Acadeno AI</strong><small>Student Success &amp; Career Intelligence</small></div></div>
        <h2>Sign in</h2>
        <p className="muted">Admins, mentors and students all sign in here. You are taken to the right dashboard for your role.</p>
        <label className="field"><span>E-mail</span><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required /></label>
        <label className="field"><span>Password</span><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        {error && <div className="state error" role="alert">{error}</div>}
        <button className="btn primary" disabled={busy}>{busy ? "Signing in…" : "Sign In"}</button>
        <small>New here? Open the activation link from your invitation e-mail to choose your password.</small>
        <small><a className="link" href="/privacy">Privacy notice</a></small>
        {demo?.enabled && (
          <div className="demo">
            <p>Demo accounts (synthetic data)</p>
            <div className="filters wrap">
              {demo.admin && <button type="button" className="btn" onClick={() => submit(null, demo.admin)}>Open as Admin</button>}
              {demo.mentor && <button type="button" className="btn" onClick={() => submit(null, demo.mentor)}>Open as Mentor</button>}
              {demo.student && <button type="button" className="btn" onClick={() => submit(null, demo.student)}>Open as Student</button>}
            </div>
          </div>
        )}
      </form>
    </div>
  );
}
