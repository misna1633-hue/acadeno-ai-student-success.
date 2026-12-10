import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, qs } from "../api";
import { Confirm, Modal } from "../components/Modal";
import { PageHead } from "../components/ent";
import { ErrorBox, Loading, Panel, Select, useFetch } from "../components/ui";
import { Icon } from "../icons";

const LC = { pending: "Pending Activation", active: "Active", inactive: "Inactive", archived: "Archived" };
const CARDS = [["not_archived", "Total Students", "Users", "total", "tone-teal"], ["active", "Active", "UserCheck", "active", "tone-green"],
  ["pending", "Pending Activation", "MailOpen", "pending", "tone-amber"], ["inactive", "Inactive", "UserMinus", "inactive", "tone-grey"],
  ["archived", "Archived", "Archive", "archived", "tone-violet"]];
export const LifecycleBadge = ({ value }) => <span className={`lc lc-${value}`}>{LC[value] ?? value}</span>;
const date = (s) => (s ? new Date(s).toLocaleDateString() : "–");

export default function StudentManagement() {
  const [params] = useSearchParams();
  const [f, setF] = useState({ q: "", course: "", cohort_id: "", mentor_id: "", status: ["not_archived", "active", "pending", "inactive", "archived", "all"].includes(params.get("status")) ? params.get("status") : "not_archived" });
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(null);       // student id shown in the detail dialog
  const [confirm, setConfirm] = useState(null); // {kind, student}
  const [note, setNote] = useState("");
  useEffect(() => { const t = setTimeout(() => { setF((x) => ({ ...x, q })); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const set = (k, v) => { setF((x) => ({ ...x, [k]: v })); setPage(1); };
  const reset = () => { setQ(""); setF({ q: "", course: "", cohort_id: "", mentor_id: "", status: "not_archived" }); setPage(1); };

  const mentors = useFetch("/mentors");
  const cohorts = useFetch("/manage/cohorts");
  const filters = useFetch("/admin/filters");
  const list = useFetch(`/manage/students${qs({ ...f, unassigned: f.mentor_id === "none" ? "true" : "", mentor_id: f.mentor_id === "none" ? "" : f.mentor_id, page, page_size: 15 })}`);
  const data = list.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const done = (msg) => { setNote(msg); setConfirm(null); list.reload(); cohorts.reload(); };

  const act = async (kind, s, body) => {
    const map = { archive: "archive", restore: "restore", deactivate: "deactivate", reactivate: "reactivate" };
    await api.post(`/manage/students/${s.student_id}/${map[kind]}`, body ?? {});
    done(`${s.name}: ${kind === "archive" ? "archived" : kind === "restore" ? "restored" : kind === "deactivate" ? "set to Inactive" : "reactivated"}.`);
  };

  return (
    <>
      <PageHead title="Student Management" sub="Search, edit, reassign, deactivate, archive and restore students. Archiving never deletes records." />
      {note && <div className="state ok" role="status">{note}</div>}
      <div className="kpis lc-kpis">
        {CARDS.map(([status, label, icon, key, tone]) => (
          <button type="button" key={key} className={`kpi clickable ${tone} ${f.status === status ? "on" : ""}`} onClick={() => set("status", status)} title={`Show ${label}`}>
            <div className="ico"><Icon name={icon} size={18} /></div>
            <div><span>{label}</span><strong>{data?.counts?.[key] ?? "–"}</strong></div>
          </button>
        ))}
      </div>
      <Panel>
        <div className="filters wrap">
          <label className="field grow"><span>Search</span><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, student ID or e-mail" /></label>
          <Select label="Course" value={f.course} onChange={(v) => set("course", v)} options={filters.data?.courses ?? []} all="All Courses" />
          <Select label="Cohort" value={f.cohort_id} onChange={(v) => set("cohort_id", v)} options={(cohorts.data ?? []).map((c) => ({ value: c.id, label: c.name }))} all="All Cohorts" />
          <Select label="Mentor" value={f.mentor_id} onChange={(v) => set("mentor_id", v)} options={[{ value: "none", label: "Unassigned" }, ...(mentors.data ?? []).map((m) => ({ value: m.id, label: m.name }))]} all="All Mentors" />
          <Select label="Account Status" value={f.status} onChange={(v) => set("status", v)} options={[{ value: "not_archived", label: "All (Except Archived)" }, ...Object.entries(LC).map(([value, label]) => ({ value, label })), { value: "all", label: "Everything" }]} />
          <button className="btn small" onClick={reset}>Reset</button>
        </div>
        {list.error ? <ErrorBox error={list.error} retry={list.reload} /> : list.loading && !data ? <Loading /> : (
          <>
            <div className="table-wrap">
              <table className={list.loading ? "dim" : ""}>
                <thead><tr><th>Student</th><th>Course</th><th>Cohort</th><th>Mentor</th><th>Status</th><th>Actions</th></tr></thead>
                <tbody>
                  {data.items.map((s) => (
                    <tr key={s.student_id}>
                      <td><button className="link linkbtn" onClick={() => setOpen(s.student_id)}><strong>{s.name}</strong></button><small>{s.student_id} · {s.email}</small></td>
                      <td>{s.course}</td><td>{s.cohort}</td><td>{s.mentor_name ?? <span className="muted">Unassigned</span>}</td>
                      <td><LifecycleBadge value={s.lifecycle} />{s.lifecycle === "archived" && <small>{date(s.archived_at)}</small>}</td>
                      <td className="actions">
                        <button className="icon-btn pen" title="View and edit" aria-label={`View and edit ${s.name}`} onClick={() => setOpen(s.student_id)}><Icon name="Pencil" size={15} /></button>
                        {s.lifecycle === "archived"
                          ? <button className="btn small" onClick={() => setConfirm({ kind: "restore", s })}>Restore</button>
                          : <>
                              {s.lifecycle === "inactive"
                                ? <button className="btn small" onClick={() => setConfirm({ kind: "reactivate", s })}>Reactivate</button>
                                : <button className="btn small" onClick={() => setConfirm({ kind: "deactivate", s })}>Deactivate</button>}
                              <button className="btn small danger" onClick={() => setConfirm({ kind: "archive", s })}>Archive</button>
                            </>}
                      </td>
                    </tr>
                  ))}
                  {!data.items.length && <tr><td colSpan="6" className="empty">No students match these filters.</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="pager">
              <span>{data.total} students</span>
              <button className="btn small" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span>Page {page} of {pages}</span>
              <button className="btn small" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          </>
        )}
      </Panel>

      {confirm && (
        <Confirm title={`${{ archive: "Archive", restore: "Restore", deactivate: "Deactivate", reactivate: "Reactivate" }[confirm.kind]} ${confirm.s.name}?`}
          confirmLabel={{ archive: "Archive Student", restore: "Restore Student", deactivate: "Deactivate", reactivate: "Reactivate" }[confirm.kind]}
          danger={confirm.kind === "archive"} onClose={() => setConfirm(null)} onConfirm={() => act(confirm.kind, confirm.s)}>
          {confirm.kind === "archive" && <p>Sign-in is disabled and the student leaves all active lists and counts. Academic records, attendance, performance history and mentor history are <strong>kept</strong>. You can restore them at any time.</p>}
          {confirm.kind === "deactivate" && <p>Sign-in is blocked and the student drops out of analytics. History is kept; you can reactivate them later.</p>}
          {confirm.kind === "restore" && <p>The student returns to their previous status and can sign in again.</p>}
          {confirm.kind === "reactivate" && <p>Sign-in is enabled again.</p>}
        </Confirm>
      )}
      {open && <StudentDialog id={open} mentors={mentors.data ?? []} cohorts={cohorts.data ?? []} onClose={() => setOpen(null)} onChanged={() => { list.reload(); cohorts.reload(); }} />}
    </>
  );
}

function StudentDialog({ id, mentors, cohorts, onClose, onChanged }) {
  const d = useFetch(`/manage/students/${id}`);
  const [form, setForm] = useState(null);
  const [mentor, setMentor] = useState("");
  const [msg, setMsg] = useState({ ok: "", err: "" });
  const [del, setDel] = useState(false);
  const s = d.data;
  useEffect(() => { if (s) { setForm({ name: s.name, email: s.email, course: s.course, cohort_id: s.cohort_id ?? "" }); setMentor(s.mentor_id ?? ""); } }, [s?.student_id, s?.email, s?.name, s?.course, s?.cohort_id, s?.mentor_id]); // eslint-disable-line
  const run = async (fn, ok) => { setMsg({ ok: "", err: "" }); try { await fn(); setMsg({ ok, err: "" }); d.reload(); onChanged(); } catch (e) { setMsg({ ok: "", err: e.message }); } };
  const archived = s?.lifecycle === "archived";

  return (
    <Modal title={s ? `${s.name} · ${s.student_id}` : "Student"} onClose={onClose} wide>
      {d.error ? <ErrorBox error={d.error} /> : !s || !form ? <Loading /> : (
        <div className="stack">
          <div className="row-between"><LifecycleBadge value={s.lifecycle} />
            <small className="muted">Registered {date(s.registered_at)} · Source {s.data_source}{s.last_login_at ? ` · Last sign-in ${date(s.last_login_at)}` : ""}</small></div>
          {archived && <div className="state warn">Archived {date(s.archived_at)}{s.archive_reason ? ` (${s.archive_reason})` : ""}. Restore to edit or change the mentor.</div>}
          {msg.ok && <div className="state ok" role="status">{msg.ok}</div>}
          {msg.err && <div className="state error" role="alert">{msg.err}</div>}

          <fieldset disabled={archived} className="grid2">
            <label className="field"><span>Name</span><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label className="field"><span>E-mail</span><input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
            <label className="field"><span>Course</span><input value={form.course} onChange={(e) => setForm({ ...form, course: e.target.value })} /></label>
            <Select label="Cohort" value={form.cohort_id} onChange={(v) => setForm({ ...form, cohort_id: v })} all="No Cohort"
              options={cohorts.filter((c) => c.status !== "archived").map((c) => ({ value: c.id, label: c.name }))} />
          </fieldset>
          {!archived && <div className="row-end"><button className="btn primary" onClick={() => run(() => api.patch(`/manage/students/${id}`, { name: form.name, email: form.email, course: form.course, ...(String(form.cohort_id) !== String(s.cohort_id ?? "") ? { cohort_id: form.cohort_id === "" ? 0 : Number(form.cohort_id) } : {}) }), "Details saved.")}>Save Details</button></div>}

          <Panel title="Mentor Assignment">
            <div className="filters wrap">
              <Select label="Assigned Mentor" value={mentor} onChange={setMentor} all="No Mentor" options={mentors.map((m) => ({ value: m.id, label: m.name }))} />
              <button className="btn" disabled={archived || String(mentor) === String(s.mentor_id ?? "")} onClick={() => run(() => api.post(`/manage/students/${id}/mentor`, { mentor_id: mentor === "" ? null : Number(mentor) }), "Mentor updated. The change is recorded in the history below.")}>Change Mentor</button>
            </div>
            <table><thead><tr><th>Mentor</th><th>From</th><th>Until</th><th>Reason</th></tr></thead><tbody>
              {s.mentor_history.map((h, i) => <tr key={i}><td>{h.mentor_name}</td><td>{date(h.assigned_at)}</td><td>{h.unassigned_at ? date(h.unassigned_at) : <span className="chip st-ok">Current</span>}</td><td>{h.reason || "–"}</td></tr>)}
              {!s.mentor_history.length && <tr><td colSpan="4" className="empty">No mentor has been assigned yet.</td></tr>}
            </tbody></table>
          </Panel>

          <Panel title="Academic Record (Preserved)">
            <div className="grid4"><div><small>Attendance</small><strong>{s.academic.attendance_pct ?? "–"}%</strong></div><div><small>Average Marks</small><strong>{s.academic.average_marks ?? "–"}</strong></div>
              <div><small>Readiness</small><strong>{s.academic.readiness_score ?? "–"}</strong></div><div><small>Band</small><strong>{s.academic.readiness_band ?? "–"}</strong></div></div>
          </Panel>

          {archived && (
            <Panel title="Danger Zone">
              <p>Permanent deletion erases this student, their scores, notes, activity and sign-in account. <strong>This cannot be undone.</strong> Use it for privacy or erasure requests, not for housekeeping — archiving is enough to hide a student.</p>
              <button className="btn danger" onClick={() => setDel(true)}>Delete Permanently…</button>
            </Panel>
          )}
        </div>
      )}
      {del && s && (
        <Confirm title="Permanently delete this student?" danger confirmLabel="Delete Forever" typeToConfirm={s.student_id}
          needsTick="I understand this is irreversible and all of this student's data will be erased." onClose={() => setDel(false)}
          onConfirm={async ({ typed, tick }) => { await api.post(`/manage/students/${id}/delete-permanently`, { confirm_student_id: typed, acknowledge: tick }); onChanged(); onClose(); }}>
          <div className="state error"><strong>Warning:</strong> {s.name} ({s.student_id}) and every related record — skills, predictions, assessments, notes, interventions, chat history, mentor history, invitations and the sign-in account — will be removed. Only an audit entry with the student ID remains.</div>
        </Confirm>
      )}
      {!s ? null : <footer className="row-end" style={{ marginTop: 12 }}><button className="btn" onClick={onClose}>Close</button></footer>}
    </Modal>
  );
}
