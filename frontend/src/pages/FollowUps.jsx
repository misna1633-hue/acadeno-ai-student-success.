import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, qs } from "../api";
import { Icon } from "../icons";
import { PageHead } from "../components/ent";
import { ErrorBox, Loading, Panel, useFetch } from "../components/ui";

const day = (iso) => { const d = new Date(`${iso}T00:00:00`); return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }); };
const when = (iso) => (iso ? day(iso.slice(0, 10)) : "");

/** The three states every follow-up list shares: nothing ever scheduled, everything done, or work to do. */
export function FollowUpState({ data, who }) {
  if (data.open.length === 0 && data.done.length === 0) return <p className="fu-empty">No follow-ups scheduled.</p>;
  if (data.open.length === 0) return <p className="fu-empty ok"><Icon name="CircleCheck" size={18} /> All follow-ups are done. {who === "mentor" ? "Nothing is waiting for you." : "Nothing is waiting on a mentor."}</p>;
  return null;
}

const Due = ({ f }) => <span className={`chip ${f.overdue ? "st-bad" : "st-info"}`}>{f.overdue ? "Overdue · " : "Due "}{day(f.due_on)}</span>;

/** Mentor: what the admin asked for, with a way to mark it done, and the history below. */
export function MentorFollowUps() {
  const s = useFetch("/mentor-followups");
  const [reply, setReply] = useState({});
  const [msg, setMsg] = useState("");
  const complete = async (f) => {
    setMsg("");
    try { await api.patch(`/mentor-followups/${f.id}`, { status: "done", completion_note: reply[f.id] ?? "" }); s.reload(); } catch (e) { setMsg(e.message); }
  };
  return (
    <>
      <PageHead title="Follow-ups" sub="Follow-ups your admin has asked you to take on, soonest first. Completed ones stay in the history." />
      {msg && <div className="state error" role="alert">{msg}</div>}
      {s.error ? <ErrorBox error={s.error} retry={s.reload} /> : !s.data ? <Loading /> : (
        <>
          <Panel title={`Assigned to you${s.data.open.length ? ` (${s.data.open.length})` : ""}`}>
            <FollowUpState data={s.data} who="mentor" />
            {s.data.open.length > 0 && (
              <ul className="fu-list">{s.data.open.map((f) => (
                <li key={f.id}>
                  <div className="fu-main">
                    <div className="fu-top"><Link className="link" to={`/students/${f.student_id}`}><strong>{f.student_name}</strong></Link><small>{f.student_id}</small><Due f={f} /></div>
                    <p>{f.note}</p>
                    <small className="muted">Asked by {f.assigned_by || "admin"} on {when(f.created_at)}</small>
                  </div>
                  <div className="fu-act">
                    <input aria-label={`Optional note for ${f.student_name}`} maxLength={500} placeholder="Add a short note (optional)" value={reply[f.id] ?? ""} onChange={(e) => setReply({ ...reply, [f.id]: e.target.value })} />
                    <button className="btn small primary" onClick={() => complete(f)}>Mark done</button>
                  </div>
                </li>
              ))}</ul>
            )}
          </Panel>
          {s.data.done.length > 0 && (
            <Panel title="History" aside={`${s.data.done.length} completed`}>
              <ul className="fu-list">{s.data.done.map((f) => (
                <li key={f.id}>
                  <div className="fu-main">
                    <div className="fu-top"><Link className="link" to={`/students/${f.student_id}`}><strong>{f.student_name}</strong></Link><small>{f.student_id}</small><span className="chip st-ok">Done {when(f.completed_at)}</span></div>
                    <p>{f.note}</p>
                    {f.completion_note && <p className="fu-reply"><Icon name="CornerDownRight" size={14} /> {f.completion_note}</p>}
                    <small className="muted">Asked by {f.assigned_by || "admin"} on {when(f.created_at)} · was due {day(f.due_on)}</small>
                  </div>
                </li>
              ))}</ul>
            </Panel>
          )}
        </>
      )}
    </>
  );
}

/** Admin: pick a student, pick one of their mentors, say what to follow up and by when. Students never see this. */
export function AdminFollowUps() {
  const [mentorFilter, setMentorFilter] = useState("");
  const s = useFetch(`/mentor-followups${qs({ mentor_id: mentorFilter })}`, [mentorFilter]);
  const mentors = useFetch("/mentors");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState([]);
  const [student, setStudent] = useState(null);
  const [mentorId, setMentorId] = useState("");
  const [note, setNote] = useState("");
  const [due, setDue] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [edit, setEdit] = useState(null);
  const options = useFetch(student ? `/mentor-followups/mentors${qs({ student_id: student.student_id })}` : null, [student?.student_id]);
  const today = new Date().toISOString().slice(0, 10);

  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return undefined; }
    const t = setTimeout(() => api.get(`/manage/students${qs({ q: q.trim(), page_size: 8 })}`).then((r) => setHits(r.items ?? [])).catch(() => setHits([])), 250);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    const list = options.data ?? [];
    setMentorId(list.length ? String(list[0].id) : "");
  }, [options.data]);

  const pick = (h) => { setStudent(h); setQ(""); setHits([]); setMsg(""); };
  const create = async (e) => {
    e.preventDefault(); setMsg(""); setBusy(true);
    try {
      await api.post("/mentor-followups", { student_id: student.student_id, mentor_id: Number(mentorId), note, due_on: due });
      setNote(""); setDue(""); setStudent(null); s.reload();
      setMsg("Follow-up assigned.");
    } catch (err) { setMsg(err.message); } finally { setBusy(false); }
  };
  const save = async () => {
    setMsg("");
    try { await api.patch(`/mentor-followups/${edit.id}`, { note: edit.note, due_on: edit.due_on }); setEdit(null); s.reload(); } catch (err) { setMsg(err.message); }
  };
  const remove = async (f) => {
    if (!window.confirm(`Delete this follow-up for ${f.student_name}?`)) return;
    try { await api.del(`/mentor-followups/${f.id}`); s.reload(); } catch (err) { setMsg(err.message); }
  };
  const noMentor = student && options.data && options.data.length === 0;

  return (
    <>
      <PageHead title="Mentor follow-ups" sub="Ask a mentor to follow up on a student by a date. Students cannot see these." />
      {msg && <div className="state" role="status">{msg}</div>}
      <Panel title="Assign a follow-up">
        <form className="fu-form" onSubmit={create}>
          <div className="field">
            <span>Student</span>
            {student ? (
              <div className="fu-picked"><strong>{student.name}</strong><small>{student.student_id}</small><button type="button" className="btn small" onClick={() => setStudent(null)}>Change</button></div>
            ) : (
              <div className="fu-search">
                <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or ID" aria-label="Search students" autoComplete="off" />
                {hits.length > 0 && <ul className="fu-hits" role="listbox">{hits.map((h) => <li key={h.student_id}><button type="button" onClick={() => pick(h)}>{h.name}<small>{h.student_id}</small></button></li>)}</ul>}
              </div>
            )}
          </div>
          <label className="field"><span>Mentor</span>
            <select required value={mentorId} onChange={(e) => setMentorId(e.target.value)} disabled={!student || !(options.data ?? []).length}>
              {!student && <option value="">Pick a student first</option>}
              {(options.data ?? []).map((m) => <option key={m.id} value={m.id}>{m.name}{m.assigned ? " (assigned)" : ""}</option>)}
            </select></label>
          <label className="field fu-wide"><span>What should the mentor follow up on?</span>
            <textarea required rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Check why attendance dropped and agree a plan with the student" /></label>
          <label className="field"><span>Follow up by</span><input required type="date" min={today} value={due} onChange={(e) => setDue(e.target.value)} /></label>
          <div className="fu-submit"><button className="btn primary" disabled={busy || !student || !mentorId || !note.trim() || !due}>{busy ? "Assigning…" : "Assign follow-up"}</button></div>
          {noMentor && <p className="muted fu-wide">No mentor has access to this student yet. Assign a mentor to the student first.</p>}
        </form>
      </Panel>

      <div className="filters"><label className="field"><span>Show mentor</span>
        <select value={mentorFilter} onChange={(e) => setMentorFilter(e.target.value)}>
          <option value="">All mentors</option>{(mentors.data ?? []).map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select></label></div>

      {s.error ? <ErrorBox error={s.error} retry={s.reload} /> : !s.data ? <Loading /> : (
        <>
          <Panel title={`Open${s.data.open.length ? ` (${s.data.open.length})` : ""}`}>
            <FollowUpState data={s.data} who="admin" />
            {s.data.open.length > 0 && (
              <ul className="fu-list">{s.data.open.map((f) => (
                <li key={f.id}>
                  <div className="fu-main">
                    <div className="fu-top"><Link className="link" to={`/students/${f.student_id}`}><strong>{f.student_name}</strong></Link><small>{f.student_id}</small><Due f={f} /></div>
                    {edit?.id === f.id ? (
                      <div className="fu-edit">
                        <textarea rows={2} maxLength={1000} value={edit.note} onChange={(e) => setEdit({ ...edit, note: e.target.value })} aria-label="Follow-up note" />
                        <input type="date" value={edit.due_on} onChange={(e) => setEdit({ ...edit, due_on: e.target.value })} aria-label="Due date" />
                        <button className="btn small primary" disabled={!edit.note.trim() || !edit.due_on} onClick={save}>Save</button><button className="btn small" onClick={() => setEdit(null)}>Cancel</button>
                      </div>
                    ) : <p>{f.note}</p>}
                    <small className="muted">For {f.mentor_name} · assigned by {f.assigned_by || "admin"} on {when(f.created_at)}</small>
                  </div>
                  {edit?.id !== f.id && (
                    <div className="fu-act">
                      <button className="btn small" onClick={() => setEdit({ id: f.id, note: f.note, due_on: f.due_on })}>Edit</button>
                      <button className="btn small" onClick={() => remove(f)}>Delete</button>
                    </div>
                  )}
                </li>
              ))}</ul>
            )}
          </Panel>
          {s.data.done.length > 0 && (
            <Panel title="History" aside={`${s.data.done.length} completed`}>
              <ul className="fu-list">{s.data.done.map((f) => (
                <li key={f.id}>
                  <div className="fu-main">
                    <div className="fu-top"><Link className="link" to={`/students/${f.student_id}`}><strong>{f.student_name}</strong></Link><small>{f.student_id}</small><span className="chip st-ok">Done {when(f.completed_at)}</span></div>
                    <p>{f.note}</p>
                    {f.completion_note && <p className="fu-reply"><Icon name="CornerDownRight" size={14} /> {f.mentor_name}: {f.completion_note}</p>}
                    <small className="muted">For {f.mentor_name} · assigned {when(f.created_at)} · was due {day(f.due_on)}</small>
                  </div>
                </li>
              ))}</ul>
            </Panel>
          )}
        </>
      )}
    </>
  );
}

/** Admin, on a student's page: ask that student's mentor to follow up by a date, and see what was already asked. Students never see it. */
export function StudentFollowUpPanel({ sid }) {
  const options = useFetch(`/mentor-followups/mentors${qs({ student_id: sid })}`, [sid]);
  const all = useFetch("/mentor-followups", [sid]);
  const [mentorId, setMentorId] = useState("");
  const [note, setNote] = useState("");
  const [due, setDue] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ ok: "", err: "" });
  const today = new Date().toISOString().slice(0, 10);
  useEffect(() => {
    const list = options.data ?? [];
    setMentorId(list.length ? String(list[0].id) : "");      // the student's own mentor is listed first
  }, [options.data]);
  const mine = (arr) => (arr ?? []).filter((f) => f.student_id === sid);
  const open = mine(all.data?.open), done = mine(all.data?.done);
  const create = async (e) => {
    e.preventDefault(); setMsg({ ok: "", err: "" }); setBusy(true);
    try {
      await api.post("/mentor-followups", { student_id: sid, mentor_id: Number(mentorId), note, due_on: due });
      setNote(""); setDue(""); all.reload(); setMsg({ ok: "Follow-up assigned to the mentor.", err: "" });
    } catch (err) { setMsg({ ok: "", err: err.message }); } finally { setBusy(false); }
  };
  const remove = async (f) => {
    if (!window.confirm("Delete this follow-up?")) return;
    try { await api.del(`/mentor-followups/${f.id}`); all.reload(); } catch (err) { setMsg({ ok: "", err: err.message }); }
  };
  const noMentor = options.data && options.data.length === 0;
  return (
    <Panel title="Assign a follow-up to the mentor" aside="Only the mentor sees this – students cannot">
      {msg.ok && <div className="state ok">{msg.ok}</div>}{msg.err && <div className="state error" role="alert">{msg.err}</div>}
      <form className="fu-form" onSubmit={create}>
        <label className="field"><span>Mentor</span>
          <select required value={mentorId} onChange={(e) => setMentorId(e.target.value)} disabled={!(options.data ?? []).length}>
            {(options.data ?? []).map((m) => <option key={m.id} value={m.id}>{m.name}{m.assigned ? " (assigned)" : ""}</option>)}
            {!options.data && <option value="">Loading…</option>}
          </select></label>
        <label className="field"><span>Follow up by</span><input required type="date" min={today} value={due} onChange={(e) => setDue(e.target.value)} /></label>
        <label className="field fu-wide"><span>What should the mentor follow up on?</span>
          <textarea required rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Check why attendance dropped and agree a plan with the student" /></label>
        <div className="fu-submit"><button className="btn primary" disabled={busy || !mentorId || !note.trim() || !due}>{busy ? "Assigning…" : "Assign follow-up"}</button></div>
        {noMentor && <p className="muted fu-wide">No mentor has access to this student yet. Assign a mentor first.</p>}
      </form>
      {all.data && (open.length + done.length === 0 ? <p className="fu-empty">No follow-ups scheduled for this student.</p>
        : open.length === 0 ? <p className="fu-empty ok"><Icon name="CircleCheck" size={18} /> All follow-ups for this student are done.</p> : null)}
      {open.length > 0 && (
        <ul className="fu-list">{open.map((f) => (
          <li key={f.id}>
            <div className="fu-main">
              <div className="fu-top"><strong>{f.mentor_name}</strong><Due f={f} /></div>
              <p>{f.note}</p>
              <small className="muted">Assigned by {f.assigned_by || "admin"} on {when(f.created_at)}</small>
            </div>
            <div className="fu-act"><button className="btn small" onClick={() => remove(f)}>Delete</button></div>
          </li>
        ))}</ul>
      )}
      {done.length > 0 && (
        <details className="fu-hist"><summary>History ({done.length} done)</summary>
          <ul className="fu-list">{done.map((f) => (
            <li key={f.id}><div className="fu-main">
              <div className="fu-top"><strong>{f.mentor_name}</strong><span className="chip st-ok">Done {when(f.completed_at)}</span></div>
              <p>{f.note}</p>
              {f.completion_note && <p className="fu-reply"><Icon name="CornerDownRight" size={14} /> {f.completion_note}</p>}
            </div></li>
          ))}</ul>
        </details>
      )}
    </Panel>
  );
}
