import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AddMentorForm } from "./Mentors";
import { api, qs } from "../api";
import { Modal } from "../components/Modal";
import { useAuth } from "../auth";
import { ErrorBox, Loading, Panel, useFetch } from "../components/ui";

const fmtDate = (iso) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "–");
const STATUS = { new: ["Not yet assessed", "st-developing"], active: ["Active", "st-strong"], left: ["Left", "st-missing"] };
const TABS = [["", "All"], ["new", "Not yet assessed"], ["active", "Active"], ["left", "Left"]];

/** May and Sep intakes run 3 months, Jul runs 6 (same rule as the server); Jan is left for the admin to pick. */
const suggestMonths = (name) => { const m = /\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*/i.exec(name || ""); return m ? ({ may: "3", sep: "3", jul: "6" })[m[1].toLowerCase()] ?? "" : ""; };
const BLANK = { name: "", email: "", course: "", cohort: "", cohort_duration: "", mentor_id: "" };

export default function Registry() {
  const { user } = useAuth();
  const admin = user.role === "admin";
  const [params, setParams] = useSearchParams();
  const tab = admin && params.get("tab") === "mentor" ? "mentor" : "student";
  const mentors = useFetch(admin ? "/mentors" : null);
  const [student, setStudent] = useState(BLANK);
  const [edit, setEdit] = useState(null);
  const [del, setDel] = useState(null);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => { const t = setTimeout(() => { setSearch(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const list = useFetch(`/admin/registry${qs({ q: search, status, page, page_size: 20 })}`);
  const filters = useFetch("/admin/filters");
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.page_size)) : 1;
  const counts = list.data?.counts;

  const saveStudent = async (e) => {
    e.preventDefault(); setBusy("student"); setMsg(null);
    try {
      const r = await api.post("/admin/registry", { ...student, cohort_duration: student.cohort_duration ? Number(student.cohort_duration) : null, mentor_id: student.mentor_id ? Number(student.mentor_id) : null });
      setMsg({ type: "ok", text: r.message, link: r.dev_activation_link });
      setStudent(BLANK); list.reload();
    } catch (err) { setMsg({ type: "error", text: err.message }); } finally { setBusy(""); }
  };
  const act = async (fn) => { try { await fn(); list.reload(); } catch (err) { setMsg({ type: "error", text: err.message }); } };
  const leave = (s) => {
    const reason = window.prompt(`Mark ${s.name} as left?\nTheir history is kept and sign-in is disabled.\n\nReason (optional):`, "");
    if (reason === null) return;
    act(async () => { const r = await api.post(`/admin/registry/${s.student_id}/leave`, { reason }); setMsg({ type: "ok", text: r.message }); });
  };
  const reinstate = (s) => window.confirm(`Reinstate ${s.name}? They can sign in again.`) &&
    act(async () => { const r = await api.post(`/admin/registry/${s.student_id}/reinstate`); setMsg({ type: "ok", text: r.message }); });
  const reset = (s) => window.confirm(`Send ${s.name} a fresh activation e-mail? Their current password stops working until they use the new link.`) &&
    act(async () => { const r = await api.post(`/admin/registry/${s.student_id}/resend-invitation`); setMsg({ type: "ok", text: r.message, link: r.dev_activation_link }); });
  const copy = (t) => navigator.clipboard?.writeText(t);

  return (
    <>
      <header className="page-head">
        <div><h1>Enrolment</h1><p className="muted">Add students and mentors, give them a sign-in, and track who is active or has left. This is the single list of every student.</p></div>
      </header>

      {admin && (
        <div className="seg-tabs" role="tablist" style={{ marginBottom: 12 }}>
          <button role="tab" aria-selected={tab === "student"} className={tab === "student" ? "on" : ""} onClick={() => setParams({})}>Students</button>
          <button role="tab" aria-selected={tab === "mentor"} className={tab === "mentor" ? "on" : ""} onClick={() => setParams({ tab: "mentor" })}>Add mentor</button>
        </div>
      )}
      {tab === "mentor" && <div style={{ maxWidth: 720 }}><AddMentorForm onAdded={() => mentors.reload()} /></div>}

      {tab === "student" && msg && (
        <div className={`state ${msg.type === "ok" ? "ok" : "error"}`} role="status"><div>
          {msg.text}
          {msg.link && <div className="secret"><span>Development only: e-mail is in console mode, so use this link</span><code>{msg.link}</code><button className="btn small" onClick={() => copy(msg.link)}>Copy</button></div>}
        </div></div>
      )}

      {tab === "student" && <>
      <div style={{ maxWidth: 720 }}>
        <Panel title="Add student">
          <form className="stack" onSubmit={saveStudent}>
            <label className="field"><span>Student name</span><input required maxLength={120} value={student.name} onChange={(e) => setStudent({ ...student, name: e.target.value })} placeholder="e.g. Misna" /></label>
            <label className="field"><span>Student e-mail</span><input required type="email" maxLength={160} value={student.email} onChange={(e) => setStudent({ ...student, email: e.target.value })} placeholder="student@gmail.com" /></label>
            <div className="two">
              <label className="field"><span>Course (optional)</span><input list="courses" maxLength={60} value={student.course} onChange={(e) => setStudent({ ...student, course: e.target.value })} /></label>
              <label className="field"><span>Cohort (optional)</span><input list="cohorts" maxLength={30} value={student.cohort} onChange={(e) => { const cohort = e.target.value; const known = (filters.data?.cohorts ?? []).includes(cohort); setStudent({ ...student, cohort, cohort_duration: known ? "" : suggestMonths(cohort) }); }} placeholder="e.g. Jan-2027" /></label>
            </div>
            {student.cohort && !(filters.data?.cohorts ?? []).includes(student.cohort) && (
              <label className="field"><span>Cohort duration (new cohort)</span>
                <select value={student.cohort_duration} onChange={(e) => setStudent({ ...student, cohort_duration: e.target.value })}>
                  <option value="">Not set</option><option value="3">3 months</option><option value="6">6 months</option></select>
                <small>May and Sep cohorts run 3 months, Jul runs 6; choose for Jan. Existing cohorts keep the duration they already have.</small></label>
            )}
            {admin && (
              <label className="field"><span>Mentor (optional)</span>
                <select value={student.mentor_id} onChange={(e) => setStudent({ ...student, mentor_id: e.target.value })}>
                  <option value="">No mentor yet</option>
                  {(mentors.data ?? []).filter((m) => m.is_active).map((m) => <option key={m.id} value={m.id}>{m.name}{m.courses.length ? ` · ${m.courses.join(", ")}` : ""}</option>)}
                </select>
                <small>The mentor gets an e-mail saying this student is theirs.</small></label>
            )}
            <datalist id="courses">{(filters.data?.courses ?? []).map((c) => <option key={c} value={c} />)}</datalist>
            <datalist id="cohorts">{(filters.data?.cohorts ?? []).map((c) => <option key={c} value={c} />)}</datalist>
            <button className="btn primary" disabled={busy === "student"}>{busy === "student" ? "Saving…" : "Save student & send invitation"}</button>
            <small>A new student receives an activation e-mail and chooses their own password; no password is ever shown or e-mailed. If the e-mail already exists, the details are updated.</small>
          </form>
        </Panel>
      </div>

      <Panel title="All students" aside={<label className="field"><span className="sr">Search</span><input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, e-mail or ID…" /></label>}>
        <div className="tabs">
          {TABS.map(([k, label]) => (
            <button key={k} className={status === k ? "on" : ""} onClick={() => { setStatus(k); setPage(1); }}>
              {label}{counts && ` (${k ? counts[k] : counts.new + counts.active + counts.left})`}
            </button>
          ))}
        </div>
        {list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.loading && !list.data ? <Loading /> : (
          <>
            <div className="table-wrap">
              <table className={list.loading ? "dim" : ""}>
                <thead><tr><th>ID</th><th>Name</th><th>E-mail</th><th>Registered</th><th>Active days</th><th>Status</th><th>Action</th></tr></thead>
                <tbody>
                  {list.data.items.map((s) => (
                    <tr key={s.student_id} className={s.status === "left" ? "faded" : ""}>
                      <td>{s.student_id}</td>
                      <td>{s.status === "new" ? <strong>{s.name}</strong> : <Link className="link" to={`/students/${s.student_id}`}><strong>{s.name}</strong></Link>}<small>{s.course} · {s.cohort}{s.cohort_duration_months ? ` (${s.cohort_duration_months} months)` : ""}{s.mentor_name ? ` · Mentor ${s.mentor_name}` : ""}</small></td>
                      <td>{s.email}</td>
                      <td>{fmtDate(s.registered_at)}</td>
                      <td><span className="chip">{s.active_days} {s.active_days === 1 ? "day" : "days"}</span></td>
                      <td><span className={`chip ${STATUS[s.status][1]}`}>{STATUS[s.status][0]}</span>{s.status === "left" && <small>{fmtDate(s.left_at)}{s.left_reason ? ` · ${s.left_reason}` : ""}</small>}</td>
                      <td className="row-actions">
                        {s.status === "left" ? <button className="btn small" onClick={() => reinstate(s)}>Reinstate</button> : (
                          <>
                            {user.role === "mentor" && <Link className="btn small" to={`/mentor?student=${s.student_id}`}>Assess</Link>}
                            <button className="btn small" onClick={() => setEdit(s)}>Edit</button>
                            <button className="btn small" onClick={() => reset(s)}>Reset password</button>
                            <button className="btn small danger" onClick={() => leave(s)}>Mark as left</button>
                          </>
                        )}
                        <button className="btn small danger" onClick={() => setDel(s)}>Delete</button>
                      </td>
                    </tr>
                  ))}
                  {!list.data.items.length && <tr><td colSpan="7" className="empty">{search || status ? "No students match." : "No students yet. Enrol the first one above."}</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="pager">
              <span>{list.data.total} students</span>
              <button className="btn small" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span>Page {page} of {pages}</span>
              <button className="btn small" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          </>
        )}
      </Panel>
      </>}
      {edit && <EditStudent s={edit} mentors={admin ? mentors.data ?? [] : null} cohorts={filters.data?.cohorts ?? []} courses={filters.data?.courses ?? []} onClose={() => setEdit(null)}
        onSaved={(r) => { setEdit(null); setMsg({ type: "ok", text: r.message, link: r.dev_activation_link }); list.reload(); }} />}
      {del && <DeleteStudent s={del} onClose={() => setDel(null)} onDone={(r) => { setDel(null); setMsg({ type: "ok", text: r.message }); list.reload(); }} />}
    </>
  );
}

function EditStudent({ s, cohorts, courses, mentors, onClose, onSaved }) {
  const [f, setF] = useState({ name: s.name, email: s.email, course: s.course ?? "", cohort: s.cohort === "Unassigned" ? "" : s.cohort ?? "", cohort_duration: "", mentor_id: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const isNew = f.cohort && !cohorts.includes(f.cohort);
  const submit = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { onSaved(await api.patch(`/admin/registry/${s.student_id}`, { ...f, cohort_duration: f.cohort_duration ? Number(f.cohort_duration) : null, mentor_id: f.mentor_id === "" ? null : Number(f.mentor_id) })); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <Modal title={`Edit ${s.student_id}`} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <label className="field"><span>Name</span><input required maxLength={120} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
        <label className="field"><span>E-mail</span><input required type="email" maxLength={160} value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          {f.email !== s.email && <small>If the student has not activated yet, a new activation e-mail goes to this address.</small>}</label>
        <div className="two">
          <label className="field"><span>Course</span><input list="ed-courses" maxLength={60} value={f.course} onChange={(e) => setF({ ...f, course: e.target.value })} /></label>
          <label className="field"><span>Cohort</span><input list="ed-cohorts" maxLength={30} value={f.cohort} onChange={(e) => setF({ ...f, cohort: e.target.value, cohort_duration: suggestMonths(e.target.value) })} />
            {s.cohort_duration_months && !isNew && <small>{s.cohort_duration_months}-month programme</small>}</label>
        </div>
        {mentors && (
          <label className="field"><span>Mentor{s.mentor_name ? ` (now ${s.mentor_name})` : ""}</span>
            <select value={f.mentor_id} onChange={(e) => setF({ ...f, mentor_id: e.target.value })}>
              <option value="">Keep as it is</option><option value="0">Remove mentor</option>
              {mentors.filter((m) => m.is_active).map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select><small>A newly chosen mentor is told by e-mail.</small></label>
        )}
        <datalist id="ed-courses">{courses.map((c) => <option key={c} value={c} />)}</datalist>
        <datalist id="ed-cohorts">{cohorts.map((c) => <option key={c} value={c} />)}</datalist>
        {isNew && <label className="field"><span>Duration of the new cohort</span><select value={f.cohort_duration} onChange={(e) => setF({ ...f, cohort_duration: e.target.value })}><option value="">Not set</option><option value="3">3 months</option><option value="6">6 months</option></select></label>}
        {err && <div className="state error" role="alert">{err}</div>}
        <div className="row-end"><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button></div>
      </form>
    </Modal>
  );
}

function DeleteStudent({ s, onClose, onDone }) {
  const [typed, setTyped] = useState("");
  const [err, setErr] = useState("");
  const go = async () => {
    setErr("");
    try { onDone(await api.del(`/admin/registry/${s.student_id}`, { confirm_student_id: typed })); } catch (x) { setErr(x.message); }
  };
  return (
    <Modal title={`Delete ${s.name}?`} onClose={onClose}>
      <div className="stack">
        <p>This permanently removes <strong>{s.name}</strong> ({s.student_id}), their sign-in, assessments, scores and history. It cannot be undone. To keep the history instead, use <em>Mark as left</em>.</p>
        <label className="field"><span>Type {s.student_id} to confirm</span><input value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus /></label>
        {err && <div className="state error" role="alert">{err}</div>}
        <div className="row-end"><button className="btn" onClick={onClose}>Cancel</button><button className="btn danger" disabled={typed.trim().toUpperCase() !== s.student_id} onClick={go}>Delete permanently</button></div>
      </div>
    </Modal>
  );
}
