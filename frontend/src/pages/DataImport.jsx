import { useState } from "react";
import { api } from "../api";
import { Icon } from "../icons";
import { Async, PageHead, downloadFile } from "../components/ent";
import { Panel, useFetch } from "../components/ui";

const STEPS = ["Upload", "Map columns", "Review", "Done"];

/** Tells the admin whether activation e-mails will really reach inboxes, and lets them send a test message first. */
function MailStatus() {
  const m = useFetch("/imports/mail-status");
  const [to, setTo] = useState("");
  const [res, setRes] = useState({ ok: "", err: "" });
  const [busy, setBusy] = useState(false);
  if (!m.data) return null;
  const send = async (e) => {
    e.preventDefault(); setBusy(true); setRes({ ok: "", err: "" });
    try { const r = await api.post("/imports/test-email", { to }); setRes({ ok: r.message, err: "" }); } catch (x) { setRes({ ok: "", err: x.message }); }
    setBusy(false);
  };
  return (
    <div className={`state ${m.data.real ? "ok" : "warn"}`} role="status" style={{ marginBottom: 14 }}>
      {m.data.real
        ? <p style={{ margin: 0 }}><strong>E-mail is on.</strong> Activation links are sent from {m.data.from} to students' real inboxes.</p>
        : <p style={{ margin: 0 }}><strong>E-mail is not set up</strong> ({m.data.problem}). Activation links are only printed in the backend terminal and will <strong>not</strong> reach students. Set <code>EMAIL_BACKEND=smtp</code> and the <code>SMTP_*</code> values in <code>backend/.env</code>, then restart the backend.</p>}
      {m.data.real && (
        <form onSubmit={send} className="filters" style={{ marginTop: 8 }}>
          <label className="field"><span>Send a test e-mail to</span><input type="email" required value={to} onChange={(e) => setTo(e.target.value)} placeholder="you@example.com" /></label>
          <button className="btn small" disabled={busy || !to}>{busy ? "Sending…" : "Send test"}</button>
        </form>
      )}
      {res.ok && <p style={{ margin: "6px 0 0" }}>{res.ok}</p>}{res.err && <p role="alert" style={{ margin: "6px 0 0" }}>{res.err}</p>}
    </div>
  );
}

export default function DataImport() {
  const [step, setStep] = useState(0);
  const [file, setFile] = useState(null);
  const [pre, setPre] = useState(null);
  const [mapping, setMapping] = useState({});
  const [val, setVal] = useState(null);
  const [opts, setOpts] = useState({ update_existing: true, send_invitations: true, cohort_duration: "auto" });
  const [job, setJob] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const history = useFetch("/imports");
  const wrap = async (fn) => { setBusy(true); setErr(""); try { await fn(); } catch (e) { setErr(e.message); } finally { setBusy(false); } };

  const template = () => wrap(async () => {
    const t = await api.get("/imports/template");
    const url = URL.createObjectURL(new Blob([t.csv], { type: "text/csv" }));
    Object.assign(document.createElement("a"), { href: url, download: t.filename }).click();
    URL.revokeObjectURL(url);
  });
  const upload = () => wrap(async () => {
    const text = await file.text();
    const r = await api.post("/imports/preview", { filename: file.name, csv_text: text });
    setPre(r); setMapping(r.mapping); setStep(1);
  });
  const validate = () => wrap(async () => { setVal(await api.post(`/imports/${pre.job_id}/validate`, { mapping, update_existing: opts.update_existing, send_invitations: opts.send_invitations, cohort_duration: opts.cohort_duration })); setStep(2); });
  const confirm = () => wrap(async () => {
    const j = await api.post(`/imports/${pre.job_id}/confirm`);
    setStep(3); poll(j.id);
  });
  const poll = (id) => {
    const t = setInterval(async () => {
      try { const j = await api.get(`/imports/${id}`); setJob(j); if (j.status === "done" || j.status === "failed") { clearInterval(t); history.reload(); } } catch { clearInterval(t); }
    }, 1200);
  };
  const reset = () => { setStep(0); setFile(null); setPre(null); setVal(null); setJob(null); setErr(""); };

  return (
    <>
      <PageHead title="Data import" sub="Upload a CSV, check the column mapping, review problems, then confirm. Blank cells are stored as unknown, not zero.">
        <button className="btn" onClick={template}><Icon name="Download" size={15} /> Download template</button>
      </PageHead>
      <ol className="steps" aria-label="Import steps">{STEPS.map((s, i) => <li key={s} className={i === step ? "on" : i < step ? "done" : ""}>{i + 1}. {s}</li>)}</ol>
      {err && <div className="state error" role="alert">{err}</div>}

      {step === 0 && (
        <Panel title="1. Choose a CSV File">
          <div className="stack">
            <input type="file" accept=".csv,text/csv" aria-label="CSV file" onChange={(e) => setFile(e.target.files[0] || null)} />
            <small>Required columns: <code>name</code>, <code>email</code>. Optional: student_id, course, cohort, mentor_email (must be an existing active mentor), attendance_percentage, average_marks, assessment_score, assignments_completed, login_count, activity_count, aptitude_score, coding_score, communication_skill_score. Maximum 5,000 rows.</small>
            <button className="btn primary" disabled={!file || busy} onClick={upload}>{busy ? "Reading…" : "Upload and continue"}</button>
          </div>
        </Panel>
      )}

      {step === 1 && pre && (
        <Panel title="2. Map Your Columns" aside={`${pre.total_rows} rows`}>
          {pre.checks.warnings.map((w) => <p key={w} className="muted">{w}</p>)}
          <div className="map-grid">
            {pre.fields.map((f) => (
              <label key={f} className="field"><span>{f}{pre.required.includes(f) ? " *" : ""}</span>
                <select value={mapping[f] ?? ""} onChange={(e) => setMapping({ ...mapping, [f]: e.target.value || null })}>
                  <option value="">— not in file —</option>{pre.headers.map((h) => <option key={h} value={h}>{h}</option>)}
                </select></label>
            ))}
          </div>
          <label className="check" style={{ margin: "12px 0" }}><input type="checkbox" checked={opts.update_existing} onChange={(e) => setOpts({ ...opts, update_existing: e.target.checked })} /> Update students who already exist (blank cells never overwrite existing values)</label>
          <label className="field" style={{ margin: "0 0 12px", maxWidth: 420 }}><span>Duration for cohorts this file creates</span>
            <select value={opts.cohort_duration} onChange={(e) => setOpts({ ...opts, cohort_duration: e.target.value })}>
              <option value="auto">Automatic (May / Sep = 3 months, Jul = 6)</option><option value="3">3 months</option><option value="6">6 months</option><option value="none">Not set</option></select>
            <small>Applies only to new cohorts; existing cohorts keep their duration. Change it later under Cohort.</small></label>
          {opts.send_invitations && <MailStatus />}
          <label className="check" style={{ margin: "0 0 12px" }}><input type="checkbox" checked={opts.send_invitations} onChange={(e) => setOpts({ ...opts, send_invitations: e.target.checked })} /> Send activation e-mails to new students now (untick to send them later in waves from User Management)</label>
          <div className="filters"><button className="btn" onClick={reset}>Cancel</button><button className="btn primary" disabled={busy} onClick={validate}>{busy ? "Checking…" : "Check data"}</button></div>
        </Panel>
      )}

      {step === 2 && val && (
        <Panel title="3. Review">
          {!val.ok ? (<><div className="state error" role="alert">{val.checks.errors.join(" ")}</div><button className="btn" onClick={() => setStep(1)}>Back to mapping</button></>) : (
            <>
              <div className="kpis">
                <div className="kpi ok"><div><span>Valid rows</span><strong>{val.valid_rows}</strong></div></div>
                <div className={`kpi ${val.error_rows ? "bad" : ""}`}><div><span>Rows with problems</span><strong>{val.error_rows}</strong><small>These are skipped</small></div></div>
                <div className="kpi"><div><span>Will create / update</span><strong>{val.will_create} / {val.will_update}</strong></div></div>
              </div>
              {val.errors.length > 0 && <div className="table-wrap"><table><thead><tr><th>Row</th><th>Column</th><th>Problem</th></tr></thead><tbody>{val.errors.map((e, i) => <tr key={i}><td>{e.row}</td><td>{e.column}</td><td>{e.message}</td></tr>)}</tbody></table></div>}
              <h4 style={{ margin: "14px 0 6px" }}>Preview of valid rows</h4>
              <div className="table-wrap"><table><thead><tr>{Object.keys(val.preview[0] ?? {}).map((k) => <th key={k}>{k}</th>)}</tr></thead><tbody>{val.preview.map((r, i) => <tr key={i}>{Object.values(r).map((v, j) => <td key={j}>{v === null ? <span className="muted">unknown</span> : String(v)}</td>)}</tr>)}</tbody></table></div>
              <div className="filters" style={{ marginTop: 12 }}><button className="btn" onClick={() => setStep(1)}>Back</button>
                <button className="btn primary" disabled={busy || !val.valid_rows} onClick={confirm}>{busy ? "Starting…" : `Import ${val.valid_rows} students`}</button></div>
              <small>New students get a pending account and, if ticked, an activation e-mail. Assigned mentors are notified. Importing does not retrain any model.</small>
            </>
          )}
        </Panel>
      )}

      {step === 3 && (
        <Panel title="4. Result">
          {!job || job.status === "processing" ? <p role="status">Processing in the background…</p> : (
            <>
              <div className={`state ${job.status === "done" ? "ok" : "error"}`}>{job.status === "done" ? "Import finished." : "Import failed."} Created {job.created}, updated {job.updated}, skipped {job.skipped}.</div>
              {job.error_count > 0 && <p><button className="btn small" onClick={() => downloadFile(`/imports/${job.id}/errors.csv`, `import_${job.id}_errors.csv`)}><Icon name="Download" size={14} /> Download problems as CSV</button></p>}
              <button className="btn primary" onClick={reset}>Import another file</button>
            </>
          )}
        </Panel>
      )}

      <Panel title="Import History">
        <Async state={history} empty={(d) => d.length === 0}>
          {(rows) => <div className="table-wrap"><table><thead><tr><th>When</th><th>File</th><th>By</th><th>Status</th><th>Created</th><th>Updated</th><th>Skipped</th><th>Problems</th></tr></thead><tbody>
            {rows.map((j) => <tr key={j.id}><td>{j.created_at.replace("T", " ")}</td><td>{j.filename}</td><td>{j.created_by}</td><td><span className={`chip ${j.status === "done" ? "st-ok" : j.status === "failed" ? "st-bad" : "st-info"}`}>{j.status}</span></td><td>{j.created}</td><td>{j.updated}</td><td>{j.skipped}</td>
              <td>{j.error_count > 0 ? <button className="btn small" onClick={() => downloadFile(`/imports/${j.id}/errors.csv`, `import_${j.id}_errors.csv`)}>{j.error_count} · CSV</button> : "–"}</td></tr>)}</tbody></table></div>}
        </Async>
      </Panel>
    </>
  );
}
