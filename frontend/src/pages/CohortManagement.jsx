import { useState } from "react";
import { api } from "../api";
import { Confirm, Modal } from "../components/Modal";
import { PageHead } from "../components/ent";
import { ErrorBox, Loading, Panel, useFetch } from "../components/ui";
import { LifecycleBadge } from "./StudentManagement";

const ST = { active: "Active", completed: "Completed", archived: "Archived" };
const date = (s) => (s ? new Date(s).toLocaleDateString() : "–");
const pick = (cur, id) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]);
const NEXT = { active: [["completed", "Mark Completed"]], completed: [["active", "Reopen"], ["archived", "Archive Cohort"]], archived: [["completed", "Restore Cohort"]] };

export default function CohortManagement() {
  const list = useFetch("/manage/cohorts");
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState(null);
  const [create, setCreate] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [del, setDel] = useState(null);
  const [note, setNote] = useState("");
  const rows = (list.data ?? []).filter((c) => filter === "all" || c.status === filter);
  const refresh = () => list.reload();

  return (
    <>
      <PageHead title="Cohort Management" sub="Create cohorts, follow them through Active → Completed → Archived, and keep their history.">
        <button className="btn primary" onClick={() => setCreate(true)}>New Cohort</button>
      </PageHead>
      {note && <div className="state ok" role="status">{note}</div>}
      <Panel>
        <div className="seg-tabs" role="tablist">
          {[["all", "All"], ["active", "Active"], ["completed", "Completed"], ["archived", "Archived"]].map(([k, l]) => (
            <button key={k} role="tab" aria-selected={filter === k} className={filter === k ? "on" : ""} onClick={() => setFilter(k)}>{l}{list.data ? ` (${k === "all" ? list.data.length : list.data.filter((c) => c.status === k).length})` : ""}</button>
          ))}
        </div>
        {list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.loading && !list.data ? <Loading /> : (
          <div className="cohort-grid">
            {rows.map((c) => (
              <article key={c.id} className={`cohort-card st-${c.status}`}>
                <header><h3>{c.name}</h3><span className={`chip ${c.status === "active" ? "st-ok" : c.status === "completed" ? "st-info" : ""}`}>{ST[c.status]}</span></header>
                <p className="muted">{c.start_date ? `${date(c.start_date)} – ${c.end_date ? date(c.end_date) : "no end date"}` : "No dates set"}{c.duration_months ? ` · ${c.duration_months} months` : ""}</p>
                <div className="grid3"><div><small>Current</small><strong>{c.students_current}</strong></div><div><small>Archived</small><strong>{c.students_archived}</strong></div><div><small>Avg Readiness</small><strong>{c.avg_readiness ?? "–"}</strong></div></div>
                <p className="muted">Courses: {c.courses.length ? c.courses.join(", ") : "None Yet"}</p>
                <footer>
                  <button className="btn small" onClick={() => setOpen(c.id)}>Students & History</button>
                  {NEXT[c.status].map(([to, label]) => <button key={to} className={`btn small ${to === "archived" ? "danger" : ""}`} onClick={() => setConfirm({ c, to, label })}>{label}</button>)}
                  <button className="btn small danger" onClick={() => setDel(c)}>Delete</button>
                </footer>
              </article>
            ))}
            {!rows.length && <div className="empty-state"><p>No cohorts in this view.</p></div>}
          </div>
        )}
      </Panel>

      {create && <CohortForm onClose={() => setCreate(false)} onSaved={(m) => { setCreate(false); setNote(m); refresh(); }} />}
      {open && <CohortDialog id={open} onClose={() => setOpen(null)} onChanged={refresh} />}
      {del && (
        <Confirm title={`Delete cohort ${del.name}?`} confirmLabel="Delete cohort and students" danger typeToConfirm={del.name} onClose={() => setDel(null)}
          onConfirm={async () => { const r = await api.del(`/manage/cohorts/${del.id}`, { confirm_name: del.name }); setNote(r.message); setDel(null); refresh(); }}>
          <p>This permanently deletes the cohort <strong>and all {del.students_current + del.students_archived} student(s) in it</strong>: their sign-ins, scores, assessments, notes and history. Mentors are kept. This cannot be undone.</p>
          <p className="muted">To keep the records instead, use <em>Archive Cohort</em>.</p>
        </Confirm>
      )}
      {confirm && (
        <Confirm title={`${confirm.label}: ${confirm.c.name}`} confirmLabel={confirm.label} danger={confirm.to === "archived"} onClose={() => setConfirm(null)}
          onConfirm={async () => { const r = await api.post(`/manage/cohorts/${confirm.c.id}/status`, { status: confirm.to }); setNote(`${confirm.c.name} is now ${ST[confirm.to]}${r.students_affected ? ` (${r.students_affected} students ${confirm.to === "archived" ? "archived" : "restored"})` : ""}.`); setConfirm(null); refresh(); }}>
          {confirm.to === "archived" && <p>All {confirm.c.students_current} current students are archived with the cohort: they leave active lists, counts and sign-in. Their academic records, attendance, performance and mentor history are <strong>kept</strong>. Nothing is deleted, and you can restore the cohort later.</p>}
          {confirm.to === "completed" && confirm.c.status === "archived" && <p>The cohort and the students that were archived with it are restored.</p>}
          {confirm.to === "completed" && confirm.c.status === "active" && <p>The cohort is marked finished. Students stay active until you archive the cohort.</p>}
          {confirm.to === "active" && <p>The cohort becomes Active again.</p>}
        </Confirm>
      )}
    </>
  );
}

/** Same rule as the server: May and Sep intakes run 3 months, Jul runs 6; Jan can be either, so it is left for the admin to pick. */
const suggestDuration = (name) => { const m = /\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*/i.exec(name || ""); return m ? ({ may: "3", sep: "3", jul: "6" })[m[1].toLowerCase()] ?? "" : ""; };

function DurationSelect({ value, onChange }) {
  return <select value={value} onChange={(e) => onChange(e.target.value)}><option value="">Custom dates</option><option value="3">3 months</option><option value="6">6 months</option></select>;
}

/** With a fixed duration the end date is calculated (last day of the programme), so it is shown read-only. */
function endFor(start, months) {
  const [y, m, d] = start.split("-").map(Number);
  const t = new Date(Date.UTC(y, m - 1 + Number(months), 1));
  const last = new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth() + 1, 0)).getUTCDate();
  t.setUTCDate(Math.min(d, last));
  t.setUTCDate(t.getUTCDate() - 1);
  return t.toISOString().slice(0, 10);
}
function EndDate({ start, months, value, onChange }) {
  if (months) return <input type="date" disabled value={start ? endFor(start, months) : ""} title="Calculated from the start date and duration" />;
  return <input type="date" value={value} onChange={(e) => onChange(e.target.value)} />;
}

function CohortForm({ onClose, onSaved }) {
  const [f, setF] = useState({ month: "", year: String(new Date().getFullYear()), start_date: "", end_date: "", duration: "" });
  const name = f.month && f.year ? `${f.month} Cohort ${f.year}` : "";
  const years = Array.from({ length: 6 }, (_, i) => String(new Date().getFullYear() - 1 + i));
  const [err, setErr] = useState("");
  const [touched, setTouched] = useState(false);   // once the admin picks a duration themselves, typing the name no longer changes it
  const submit = async (e) => {
    e.preventDefault(); setErr("");
    try { await api.post("/cohorts", { name, start_date: f.start_date || null, end_date: f.duration ? null : f.end_date || null, duration_months: f.duration ? Number(f.duration) : null }); onSaved(`Cohort "${name}" created. Imports for this cohort will join it automatically.`); } catch (x) { setErr(x.message); }
  };
  return (
    <Modal title="New Cohort" onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <div className="grid2">
          <label className="field"><span>Month</span><select required value={f.month} onChange={(e) => setF({ ...f, month: e.target.value, duration: touched ? f.duration : suggestDuration(e.target.value) })}>
            <option value="">Choose a month</option>{["January","February","March","April","May","June","July","August","September","October","November","December"].map((m) => <option key={m} value={m}>{m}</option>)}</select></label>
          <label className="field"><span>Year</span><select required value={f.year} onChange={(e) => setF({ ...f, year: e.target.value })}>{years.map((y) => <option key={y} value={y}>{y}</option>)}</select></label>
        </div>
        <p className="muted">Cohort name: <strong>{name || "choose a month and year"}</strong></p>
        <div className="grid3"><label className="field"><span>Duration</span><DurationSelect value={f.duration} onChange={(v) => { setTouched(true); setF({ ...f, duration: v }); }} /></label>
          <label className="field"><span>Start Date</span><input type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></label>
          <label className="field"><span>End Date</span><EndDate start={f.start_date} months={f.duration} value={f.end_date} onChange={(v) => setF({ ...f, end_date: v })} /></label></div>
        <p className="muted">May and Sep cohorts run 3 months, Jul runs 6 months; a Jan cohort can be either, so choose its duration.</p>
        {err && <div className="state error" role="alert">{err}</div>}
        <div className="row-end"><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary">Create Cohort</button></div>
      </form>
    </Modal>
  );
}

function CohortDialog({ id, onClose, onChanged }) {
  const d = useFetch(`/manage/cohorts/${id}`);
  const c = d.data;
  const [f, setF] = useState(null);
  const [msg, setMsg] = useState({ ok: "", err: "" });
  if (c && !f) setF({ name: c.name, description: c.description ?? "", start_date: c.start_date ?? "", end_date: c.end_date ?? "", duration: c.duration_months ? String(c.duration_months) : "" });
  const save = async () => {
    setMsg({ ok: "", err: "" });
    try { await api.patch(`/manage/cohorts/${id}`, { name: f.name, description: f.description, start_date: f.start_date || null, end_date: f.duration ? null : f.end_date || null, duration_months: f.duration ? Number(f.duration) : 0 }); setMsg({ ok: "Cohort saved.", err: "" }); d.reload(); onChanged(); }
    catch (e) { setMsg({ ok: "", err: e.message }); }
  };
  const locked = c?.status === "archived";
  return (
    <Modal title={c ? `${c.name} · ${ST[c.status]}` : "Cohort"} onClose={onClose} wide>
      {d.error ? <ErrorBox error={d.error} /> : !c || !f ? <Loading /> : (
        <div className="stack">
          {msg.ok && <div className="state ok">{msg.ok}</div>}{msg.err && <div className="state error" role="alert">{msg.err}</div>}
          {locked && <div className="state warn">Archived {date(c.archived_at)}. This is a read-only historical record; restore the cohort to edit it.</div>}
          <fieldset disabled={locked} className="grid2">
            <label className="field"><span>Name</span><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
            <label className="field"><span>Description</span><input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} maxLength={255} /></label>
            <label className="field"><span>Duration</span><DurationSelect value={f.duration} onChange={(v) => setF({ ...f, duration: v })} /></label>
            <label className="field"><span>Start Date</span><input type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></label>
            <label className="field"><span>End Date</span><EndDate start={f.start_date} months={f.duration} value={f.end_date} onChange={(v) => setF({ ...f, end_date: v })} /></label>
          </fieldset>
          {!locked && <div className="row-end"><button className="btn primary" onClick={save}>Save Cohort</button></div>}
          <div className="grid4"><div><small>Total Ever</small><strong>{c.students_total}</strong></div><div><small>Avg Attendance</small><strong>{c.avg_attendance ?? "–"}%</strong></div>
            <div><small>Avg Marks</small><strong>{c.avg_marks ?? "–"}</strong></div><div><small>Avg Readiness</small><strong>{c.avg_readiness ?? "–"}</strong></div></div>
          <div className="table-wrap"><table><thead><tr><th>Student</th><th>Course</th><th>Mentor</th><th>Status</th></tr></thead><tbody>
            {c.students.map((s) => <tr key={s.student_id}><td><strong>{s.name}</strong><small>{s.student_id}</small></td><td>{s.course}</td><td>{s.mentor_name ?? "–"}</td><td><LifecycleBadge value={s.lifecycle} /></td></tr>)}
            {!c.students.length && <tr><td colSpan="4" className="empty">No students in this cohort.</td></tr>}
          </tbody></table></div>
        </div>
      )}
    </Modal>
  );
}
