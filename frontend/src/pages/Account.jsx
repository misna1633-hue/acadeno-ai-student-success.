import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Panel } from "../components/ui";

export function PasswordForm({ forced = false, onDone }) {
  const { update, user } = useAuth();
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (next !== again) { setMsg({ type: "error", text: "The two new passwords do not match." }); return; }
    setBusy(true); setMsg(null);
    try {
      const r = await api.post("/auth/change-password", { current_password: cur, new_password: next });
      update({ ...user, ...r.user });
      setCur(""); setNext(""); setAgain("");
      setMsg({ type: "ok", text: "Password changed." });
      onDone?.();
    } catch (err) { setMsg({ type: "error", text: err.message }); } finally { setBusy(false); }
  };

  return (
    <form className="stack" onSubmit={submit}>
      <label className="field"><span>{forced ? "Temporary password you were given" : "Current password"}</span><input type="password" required value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" /></label>
      <label className="field"><span>New password (at least 8 characters)</span><input type="password" required minLength={8} value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" /></label>
      <label className="field"><span>Repeat new password</span><input type="password" required minLength={8} value={again} onChange={(e) => setAgain(e.target.value)} autoComplete="new-password" /></label>
      {msg && <div className={`state ${msg.type === "ok" ? "ok" : "error"}`} role="status">{msg.text}</div>}
      <button className="btn primary" disabled={busy}>{busy ? "Saving…" : "Change password"}</button>
    </form>
  );
}

export function ForcePassword() {
  const { logout } = useAuth();
  return (
    <div className="login single">
      <div className="login-card">
        <h2>Choose your own password</h2>
        <p className="muted">You signed in with a temporary password. Set a new one to continue.</p>
        <PasswordForm forced />
        <button className="btn ghost-dark small" onClick={logout}>Sign out</button>
      </div>
    </div>
  );
}

export default function Account() {
  const { user } = useAuth();
  return (
    <>
      <header className="page-head"><div><h1>My account</h1><p className="muted">{user.name} · {user.email}</p></div></header>
      <div className="settings-center"><Panel title="Change password"><PasswordForm /></Panel></div>
    </>
  );
}
