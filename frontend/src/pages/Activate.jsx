import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, session } from "../api";
import { useAuth } from "../auth";
import { Link } from "react-router-dom";

export default function Activate() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const nav = useNavigate();
  const { user: current, update } = useAuth();
  const [info, setInfo] = useState(null);
  const [err, setErr] = useState("");
  const [form, setForm] = useState({ password: "", confirm: "", student_id: "", accept: false });
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (!token) { setErr("This link is incomplete."); return; } api.get(`/auth/invitation/${encodeURIComponent(token)}`).then(setInfo).catch((e) => setErr(e.message)); }, [token]);

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (form.password !== form.confirm) { setErr("The two passwords do not match."); return; }
    setBusy(true);
    try {
      const r = await api.post("/auth/activate", { token, password: form.password, student_id: form.student_id, accept_privacy: form.accept });
      session.save(r.token, r.user); update(r.user); nav(r.user.role === "student" ? "/me" : "/", { replace: true });
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  return (
    <div className="login">
      <div className="login-copy"><h1>Welcome to Acadeno AI</h1><p>Choose your own password to activate your account. The link works once.</p></div>
      <form className="login-card" onSubmit={submit}>
        <h2>Activate account</h2>
        {err && <div className="state error" role="alert">{err}</div>}
        {info && (<>
          <p className="muted">{info.name} · {info.email}</p>
          {current && current.email !== info.email && <p className="muted">This browser is signed in as {current.email}. Activating switches it to the account above.</p>}
          {info.needs_student_id && <label className="field"><span>Your student ID (from your program office)</span><input required value={form.student_id} onChange={(e) => setForm({ ...form, student_id: e.target.value })} autoComplete="off" /></label>}
          <label className="field"><span>New password (at least 8 characters)</span><input required type="password" minLength={8} autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
          <label className="field"><span>Repeat password</span><input required type="password" minLength={8} autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} /></label>
          <label className="consent"><input type="checkbox" required checked={form.accept} onChange={(e) => setForm({ ...form, accept: e.target.checked })} />
            <span>I have read the <Link to="/privacy" target="_blank">privacy notice</Link> and agree that my data is processed as described, including by the AI services named in it.</span></label>
          <button className="btn primary" disabled={busy || !form.accept}>{busy ? "Activating…" : "Activate and sign in"}</button>
        </>)}
        {!info && !err && <p role="status">Checking your link…</p>}
        <a className="link" href="/login">Back to sign in</a>
      </form>
    </div>
  );
}
