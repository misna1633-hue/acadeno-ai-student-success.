import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, qs } from "../api";
import { useAuth } from "../auth";
import { ErrorBox, Panel, fmt, useFetch } from "../components/ui";

const FIELD_LABEL = { project_quality_score: "Project quality", projects_completed: "Projects completed", mock_interview_score: "Mock interview score", resume_score: "Resume score" };

export default function Mentor() {
  const [params, setParams] = useSearchParams();
  const sid = params.get("student") ?? "";
  const rub = useFetch("/admin/rubrics");
  const [kind, setKind] = useState("project");
  const [ratings, setRatings] = useState({});
  const [title, setTitle] = useState("");
  const [comments, setComments] = useState("");
  const [isNew, setIsNew] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const [q, setQ] = useState("");
  const [hits, setHits] = useState([]);
  const history = useFetch(sid ? `/admin/assessments${qs({ student_id: sid, limit: 100 })}` : null, [result]);
  const { user } = useAuth();
  const profile = useFetch(sid ? `/students/${sid}/profile` : null);

  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = setTimeout(() => api.get(`/admin/registry${qs({ q: q.trim(), status: "enrolled", page_size: 6 })}`).then((r) => setHits(r.items)).catch(() => {}), 300);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => { setRatings({}); setResult(null); setError(""); }, [kind, sid]);

  const crit = rub.data?.rubrics[kind]?.criteria ?? [];
  const rated = crit.filter((c) => ratings[c.key]).length;
  const live = rated === crit.length && crit.length ? ((crit.reduce((s, c) => s + ratings[c.key], 0) / crit.length - 1) / 4) * 100 : null;
  const pick = (id) => { setParams({ student: id }); setQ(""); setHits([]); };

  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError("");
    try {
      setResult(await api.post("/admin/assessments", { student_id: sid, kind, title, ratings, comments, counts_as_new_project: isNew }));
      setRatings({}); setTitle(""); setComments("");
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  };

  return (
    <>
      <header className="page-head"><div><h1>Mentor assessment</h1><p className="muted">Rate projects, mock interviews and resumes with a rubric. Scores update the student’s record, readiness and risk right away.</p></div></header>

      <Panel title="1. Student">
        {sid ? (
          <div className="picked-student">
            <div><strong>{profile.data?.student.name ?? sid}</strong><small>{sid}{profile.data && ` · ${profile.data.student.course}`}</small></div>
            {profile.data && <div className="mini"><span>Project quality <b>{fmt(profile.data.student.project_quality_score)}</b></span><span>Mock interview <b>{fmt(profile.data.student.mock_interview_score)}</b></span><span>Resume <b>{fmt(profile.data.student.resume_score)}</b></span></div>}
            <button className="btn small" onClick={() => setParams({})}>Change</button>
            <Link className="link" to={`/students/${sid}`}>Open profile</Link>
          </div>
        ) : (
          <>
            <label className="field"><span>Search by name or ID</span><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. ACD-0042 or Asha" autoFocus /></label>
            {hits.length > 0 && <ul className="hits">{hits.map((h) => <li key={h.student_id}><button onClick={() => pick(h.student_id)}><strong>{h.name}</strong><small>{h.student_id} · {h.course}</small></button></li>)}</ul>}
          </>
        )}
      </Panel>

      {sid && history.data && (
        <Panel title="Assessments already sent to this student" aside={<small>{history.data.length} in total</small>}>
          {history.data.length === 0 ? <p className="muted">No assessment has been sent to this student yet.</p> : (
            <>
              <div className="stats">{Object.entries(rub.data?.rubrics ?? {}).map(([k, v]) => {
                const mine = history.data.filter((a) => a.kind === k);
                return <div className="stat" key={k}><span>{v.label}</span><strong>{mine.length}</strong><small>{mine[0] ? `latest ${fmt(mine[0].score, 1)}/100` : "none yet"}</small></div>;
              })}</div>
              <ul className="feed">{history.data.map((a) => (
                <li key={a.id}><div><strong>{rub.data?.rubrics[a.kind]?.label ?? a.kind}{a.title && `: ${a.title}`}</strong>
                  <small>{a.created_at.replace("T", " ")} · {a.assessor === user?.name || a.assessor === user?.full_name ? "you" : a.assessor}</small>{a.comments && <p>{a.comments}</p>}</div><b>{fmt(a.score, 1)}</b></li>
              ))}</ul>
            </>
          )}
        </Panel>
      )}

      {sid && rub.data && (
        <Panel title="2. New assessment" aside={<small>{rub.data.scale}</small>}>
          <div className="tabs">
            {Object.entries(rub.data.rubrics).map(([k, v]) => <button key={k} className={kind === k ? "on" : ""} onClick={() => setKind(k)}>{v.label}</button>)}
          </div>
          <form onSubmit={submit}>
            {kind !== "resume" && (
              <label className="field"><span>{kind === "project" ? "Project name" : "Interview round"}</span>
                <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={160} placeholder={kind === "project" ? "e.g. Churn prediction capstone" : "e.g. Technical round 1"} />
              </label>
            )}
            <div className="rubric">
              {crit.map((c) => (
                <div key={c.key} className="crit">
                  <div><strong>{c.label}</strong><small>{c.hint}</small></div>
                  <div className="rating" role="radiogroup" aria-label={c.label}>
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button type="button" key={n} role="radio" aria-checked={ratings[c.key] === n} className={ratings[c.key] === n ? "on" : ""} onClick={() => setRatings({ ...ratings, [c.key]: n })}>{n}</button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            {kind === "project" && <label className="check"><input type="checkbox" checked={isNew} onChange={(e) => setIsNew(e.target.checked)} /> Count as a newly completed project (untick for a re-evaluation of an earlier one)</label>}
            <label className="field"><span>Feedback for the student (they can see this)</span><textarea rows={3} value={comments} onChange={(e) => setComments(e.target.value)} maxLength={2000} placeholder="What went well, what to improve next…" /></label>
            {error && <ErrorBox error={error} />}
            <div className="actions">
              <button className="btn primary" disabled={busy || live === null}>{busy ? "Saving…" : "Save assessment"}</button>
              <span className="muted">{live === null ? `Rate all criteria (${rated}/${crit.length})` : <>Score: <strong>{fmt(live, 1)}</strong> / 100</>}</span>
            </div>
          </form>
        </Panel>
      )}

      {result && (
        <Panel title="Sent: the student can now see this assessment">
          <p>Assessment score <strong>{fmt(result.score, 1)}</strong>/100 recorded by {result.assessor}.</p>
          <div className="table-wrap"><table>
            <thead><tr><th>Field</th><th>Before</th><th>After</th></tr></thead>
            <tbody>{Object.entries(result.changes).map(([f, v]) => <tr key={f}><td>{FIELD_LABEL[f] ?? f}</td><td>{fmt(v.from, 1)}</td><td><strong>{fmt(v.to, 1)}</strong></td></tr>)}</tbody>
          </table></div>
          {result.impact && (
            <div className="stats">
              <div className="stat"><span>Placement readiness</span><strong>{fmt(result.impact.readiness.from, 1)} → {fmt(result.impact.readiness.to, 1)}</strong></div>
              <div className="stat"><span>Engagement risk</span><strong>{fmt(result.impact.risk_prob.from * 100)}% → {fmt(result.impact.risk_prob.to * 100)}%</strong></div>
              <div className="stat"><span>Predicted score</span><strong>{fmt(result.impact.predicted_score.from, 1)} → {fmt(result.impact.predicted_score.to, 1)}</strong></div>
            </div>
          )}
        </Panel>
      )}

    </>
  );
}
