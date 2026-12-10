import { useState } from "react";
import { Link } from "react-router-dom";
import { api, qs } from "../api";
import { useAuth } from "../auth";
import { Async, PageHead } from "../components/ent";
import { Confirm } from "../components/Modal";
import { Panel, useFetch } from "../components/ui";

const STATUS_CLASS = { active: "st-ok", invited: "st-info", pending: "", expired: "st-warn", deactivated: "st-bad" };

export default function Users() {
  const { user: me } = useAuth();
  const [del, setDel] = useState(null);
  const staff = useFetch("/admin/system-users");
  const sum = useFetch("/invitations/summary");
  const cohorts = useFetch("/cohorts");
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const logs = useFetch(`/audit-logs${qs({ page, page_size: 20, action })}`);
  const [msg, setMsg] = useState(null);
  const [wave, setWave] = useState({ cohort_id: "", wave: "" });
  const run = async (fn) => { try { const r = await fn(); setMsg({ ok: true, text: r.message || "Done.", link: r.dev_activation_link }); staff.reload(); sum.reload(); logs.reload(); } catch (e) { setMsg({ ok: false, text: e.message }); } };

  return (
    <>
      <PageHead title="User management" sub="Staff accounts, activation invitations and the audit log." />
      {msg && <div className={`state ${msg.ok ? "ok" : "error"}`} role="status"><div>{msg.text}{msg.link && <div className="secret"><span>Dev mail console:</span><code>{msg.link}</code></div>}</div></div>}

      <Async state={sum}>
        {(d) => (
          <div className="kpis">
            {Object.entries(d.accounts).map(([k, v]) => <div key={k} className="kpi"><div><span>{k[0].toUpperCase() + k.slice(1)} accounts</span><strong>{v}</strong></div></div>)}
            <div className="kpi"><div><span>Expired invitations</span><strong>{d.expired_invitations}</strong></div></div>
            <div className={`kpi ${d.email.failed ? "bad" : ""}`}><div><span>E-mails failed / sent</span><strong>{d.email.failed} / {d.email.sent}</strong>
              {d.email.failed > 0 && <button className="btn small" onClick={() => run(() => api.post("/invitations/retry-failed"))}>Retry failed</button>}</div></div>
          </div>
        )}
      </Async>

      <div className="grid g-1-1">
        <Panel title="Send student invitations (a wave)">
          <form className="stack" onSubmit={(e) => { e.preventDefault(); run(() => api.post("/invitations/send-wave", { cohort_id: wave.cohort_id ? Number(wave.cohort_id) : null, wave: wave.wave || null })); }}>
            <label className="field"><span>Cohort (leave empty for all pending students)</span><select value={wave.cohort_id} onChange={(e) => setWave({ ...wave, cohort_id: e.target.value })}><option value="">All cohorts</option>{(cohorts.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
            <label className="field"><span>Wave label (optional)</span><input maxLength={60} value={wave.wave} onChange={(e) => setWave({ ...wave, wave: e.target.value })} placeholder="e.g. Week 1" /></label>
            <button className="btn primary">Send invitations</button>
            <small>Only students with a pending (not yet invited) account are included. Links are single-use and expire after 72 hours. Nobody receives a password by e-mail.</small>
          </form>
        </Panel>
        <Panel title="Invite staff"><p className="muted">Admins and mentors are invited from the <Link className="link" to="/registry?tab=mentor">Enrolment</Link> page.</p></Panel>
      </div>

      <Panel title="Staff accounts">
        <Async state={staff} empty={(d) => d.length === 0}>
          {(rows) => <div className="table-wrap"><table><thead><tr><th>Name</th><th>Role</th><th>Status</th><th>Last sign-in</th><th>Actions</th></tr></thead><tbody>
            {rows.map((u) => (
              <tr key={u.id}><td><strong>{u.name}</strong><small>{u.email}</small></td><td>{u.role}</td><td><span className={`chip ${STATUS_CLASS[u.status]}`}>{u.status}</span></td><td>{u.last_login_at ? u.last_login_at.replace("T", " ").slice(0, 16) : "–"}</td>
                <td className="row-actions">
                  {u.status !== "active" && u.status !== "deactivated" && <button className="btn small" onClick={() => run(() => api.post(`/admin/system-users/${u.id}/resend-invitation`))}>Resend invitation</button>}
                  {u.status === "deactivated" ? <button className="btn small" onClick={() => run(() => api.patch(`/admin/system-users/${u.id}`, { is_active: true }))}>Reactivate</button> : <button className="btn small danger" onClick={() => window.confirm(`Deactivate ${u.name}?`) && run(() => api.patch(`/admin/system-users/${u.id}`, { is_active: false }))}>Deactivate</button>}
                  {u.id !== me.id && <button className="btn small danger" onClick={() => setDel(u)}>Delete</button>}
                </td></tr>
            ))}</tbody></table></div>}
        </Async>
      </Panel>

      <Panel title="Audit log" aside={<select aria-label="Filter by action" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}><option value="">All actions</option>{["login", "login_failed", "student_enrolled", "staff_invited", "invitation_wave_sent", "account_activated", "csv_import_legacy", "import_done", "lms_sync", "report_downloaded"].map((a) => <option key={a} value={a}>{a}</option>)}</select>}>
        <Async state={logs} empty={(d) => d.items.length === 0}>
          {(d) => (<>
            <div className="table-wrap"><table><thead><tr><th>Time</th><th>Who</th><th>Action</th><th>Target</th><th>Detail</th><th>IP</th></tr></thead><tbody>
              {d.items.map((l) => <tr key={l.id}><td>{l.at.replace("T", " ")}</td><td>{l.actor}<small>{l.role}</small></td><td>{l.action}</td><td>{l.target}</td><td><code>{l.detail ? JSON.stringify(l.detail).slice(0, 80) : ""}</code></td><td>{l.ip}</td></tr>)}</tbody></table></div>
            <div className="pager"><span>{d.total} events</span><button className="btn small" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><span>Page {page}</span><button className="btn small" disabled={page * 20 >= d.total} onClick={() => setPage(page + 1)}>Next</button></div>
          </>)}
        </Async>
      </Panel>
      {del && (
        <Confirm title={`Delete ${del.name}?`} confirmLabel={`Delete ${del.role}`} danger typeToConfirm={del.email} onClose={() => setDel(null)}
          onConfirm={async () => { const d = del; setDel(null); await run(() => api.del(`/admin/system-users/${d.id}`, { confirm_email: d.email })); }}>
          <p>This permanently deletes the {del.role}'s account. {del.role === "mentor" ? "Their students are kept but will have no mentor until you assign a new one. " : ""}This cannot be undone.</p>
        </Confirm>
      )}
    </>
  );
}
