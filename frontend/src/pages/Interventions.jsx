import { useState } from "react";
import { Link } from "react-router-dom";
import { api, qs } from "../api";
import { ErrorBox, Loading, Panel, Select, useFetch } from "../components/ui";

const STATUS = [{ value: "open", label: "Open" }, { value: "in_progress", label: "In progress" }, { value: "done", label: "Done" }];

export default function Interventions() {
  const [status, setStatus] = useState("");
  const [msg, setMsg] = useState("");
  const [form, setForm] = useState({ student_id: "", action: "", priority: "medium" });
  const { data, error, loading, reload } = useFetch(`/admin/interventions${qs({ status })}`);

  const update = async (id, s) => { await api.patch(`/admin/interventions/${id}`, { status: s }); reload(); };
  const auto = async () => {
    setMsg("");
    try { const r = await api.post("/admin/interventions/auto?limit=25"); setMsg(r.created ? `Created ${r.created} AI-suggested actions for high-risk students.` : "Every high-risk student already has an open action."); reload(); }
    catch (e) { setMsg(e.message); }
  };
  const add = async (e) => {
    e.preventDefault(); setMsg("");
    try { await api.post("/admin/interventions", { ...form, student_id: form.student_id.trim().toUpperCase() }); setForm({ student_id: "", action: "", priority: "medium" }); reload(); }
    catch (err) { setMsg(err.message); }
  };

  return (
    <>
      <header className="page-head">
        <div><h1>Interventions</h1><p className="muted">The action step: every flagged student gets an owner, a next step and a status.</p></div>
        <button className="btn primary" onClick={auto}>Create actions for high-risk students</button>
      </header>
      {msg && <div className="state" role="status">{msg}</div>}
      <Panel title="Log an action">
        <form className="filters wrap" onSubmit={add}>
          <label className="field"><span>Student ID</span><input required value={form.student_id} onChange={(e) => setForm({ ...form, student_id: e.target.value })} placeholder="ACD-0001" /></label>
          <label className="field grow"><span>Action</span><input required value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value })} placeholder="e.g. Call student and agree a catch-up plan" /></label>
          <Select label="Priority" value={form.priority} onChange={(v) => setForm({ ...form, priority: v })} options={["high", "medium", "low"]} />
          <button className="btn">Add action</button>
        </form>
      </Panel>
      <Panel title="Action board" aside={<Select label="Status" value={status} onChange={setStatus} options={STATUS} all="All" />}>
        {error ? <ErrorBox error={error} retry={reload} /> : loading && !data ? <Loading /> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Student</th><th>Action</th><th>Priority</th><th>Owner</th><th>Status</th></tr></thead>
              <tbody>
                {data.map((i) => (
                  <tr key={i.id}>
                    <td><Link className="link" to={`/students/${i.student_id}`}><strong>{i.student_name}</strong></Link><small>{i.student_id}</small></td>
                    <td className="wide">{i.action}{i.note && <small>{i.note}</small>}</td>
                    <td><span className={`badge prio-${i.priority}`}>{i.priority}</span></td>
                    <td>{i.created_by}<small>{i.created_at.replace("T", " ")}</small></td>
                    <td>
                      <select aria-label="Status" value={i.status} onChange={(e) => update(i.id, e.target.value)}>
                        {STATUS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                      </select>
                    </td>
                  </tr>
                ))}
                {!data.length && <tr><td colSpan="5" className="empty">No actions yet. Use “Create actions for high-risk students” to start.</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}
