import { useEffect, useId, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Area, AreaChart, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, qs } from "../api";
import { titleCase } from "../format";
import { useAuth } from "../auth";
import { AiNote } from "../components/Privacy";
import { StudentFollowUpPanel } from "./FollowUps";
import { COLORS, ErrorBox, Loading, Meter, Panel, RISK_COLOR, RichText, RiskBadge, Select, fmt, pct, useFetch } from "../components/ui";

const TABS = [["summary", "Summary"], ["skills", "Skills & Roles"], ["plan", "AI Plan & Assistant"], ["jobmatch", "Job Match"], ["whatif", "What-If"]];

export default function Workspace({ embedded = false }) {
  const { id } = useParams();
  const { user } = useAuth();
  const admin = user.role !== "student";  // staff: admins and mentors (the server limits which students a mentor can open)
  const sid = admin ? id : user.student_id;
  const [role, setRole] = useState("");
  const [params] = useSearchParams();
  const wanted = params.get("tab") === "assistant" ? "plan" : params.get("tab");
  const startTab = TABS.some(([k]) => k === wanted) ? wanted : "summary";
  const [tab, setTab] = useState(startTab);
  useEffect(() => { setRole(""); setTab(startTab); }, [sid]); // eslint-disable-line

  const roles = useFetch("/roles");
  const { data: p, error, loading, reload } = useFetch(sid ? `/students/${sid}/profile${qs({ role })}` : null);
  if (!sid) return <Panel title="Welcome"><div className="state">Your account is set up, but no learning data has been recorded yet. Your mentor will add your assessments soon, and your plan will appear here.</div></Panel>;
  if (error) return <ErrorBox error={error} retry={reload} />;
  if (!p) return <Loading label="Building the student profile…" />;
  if (p.profile_type === "common_schema") return <LeanProfile p={p} staff={admin} />;
  if (p.not_assessed) {
    return (
      <>
        {admin && <Link to="/registry" className="link back">Enrolment</Link>}
        <header className="page-head"><div><h1>{p.student.name}</h1><p className="muted">{p.student.student_id} · {p.student.course} · {p.student.cohort}{p.cohort_info?.duration_months ? ` (${p.cohort_info.duration_months} months)` : ""}</p></div>
          {user.role === "mentor" && <Link className="btn" to={`/mentor?student=${p.student.student_id}`}>Add mentor assessment</Link>}</header>
        <Panel title={admin ? "Not yet assessed" : "Welcome"}>
          <div className="state">{admin
            ? "This student is enrolled but has no learning data yet. Scores, risk and recommendations appear after their first data import (Import data, using the same e-mail)."
            : "Your account is ready. Your mentor will record your first assessments soon, and your learning plan will appear here."}</div>
        </Panel>
        <JobMatch sid={p.student.student_id} />
      </>
    );
  }
  const s = p.student;

  return (
    <>
      {admin && <Link to="/students" className="link back">All Students</Link>}
      <header className="page-head">
        <div>
          {admin ? <><h1>{s.name}</h1><p className="muted">{s.student_id} · {s.course} · {s.cohort}</p></> : embedded ? null : <h2 style={{ fontSize: "1.15rem" }}>My Learning Plan</h2>}
        </div>
        <div className="filters">
          {user.role === "mentor" && <Link className="btn" to={`/mentor?student=${sid}`}>Add mentor assessment</Link>}
          <Select label="Target role" value={p.target_role} onChange={setRole} options={(roles.data ?? []).map((r) => r.name)} />
        </div>
      </header>

      {p.status === "left" && <div className="state warn">This student left the program{p.left_at ? ` on ${p.left_at}` : ""}{p.left_reason ? ` (${p.left_reason})` : ""}. Their history is kept for reporting.</div>}
      <div className="tabs" role="tablist">
        {TABS.filter(([k]) => (admin ? true : !["whatif", "plan", "jobmatch"].includes(k))).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>

      {tab === "summary" && <Summary p={p} />}
      {tab === "skills" && <Skills p={p} setRole={setRole} />}
      {tab === "plan" && <><Plan sid={sid} p={p} admin={admin} /><Assistant sid={sid} role={p.target_role} /></>}
      {tab === "jobmatch" && <JobMatch sid={sid} />}
      {tab === "whatif" && admin && <WhatIf sid={sid} p={p} />}
      {tab !== "summary" && user.role === "mentor" && <FeedbackSender sid={sid} />}
      {tab !== "summary" && admin && <Notes sid={sid} />}
      {user.role === "admin" && <StudentFollowUpPanel sid={sid} />}
    </>
  );
}

/* ------------------------------------------------------------------ summary */
/** Small "i" button; the explanation opens on hover, keyboard focus or tap. */
export function InfoTip({ label, children, inline = false, align = "left" }) {
  const [open, setOpen] = useState(false);
  return (
    <span className={`info-tip${inline ? " inline" : ""}${align === "right" ? " right" : ""}`} onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" aria-label={label} aria-expanded={open} onClick={() => setOpen((o) => !o)} onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}>i</button>
      {open && <div className="info-pop" role="tooltip">{children}</div>}
    </span>
  );
}

export function Summary({ p }) {
  const { user } = useAuth();
  const staff = user.role !== "student";   // students never see the risk model, its drivers or placement probability
  const { prediction: pr, readiness: r, student: s } = p;
  const gid = useId().replace(/:/g, "");
  const weekly = p.weekly_activity.map((v, i) => ({ week: `W${i + 1}`, activity: v }));
  const metrics = [
    ["Attendance", `${fmt(s.attendance_pct)}%`], ["Assessment average", fmt(s.avg_assessment_score)],
    ["Assignments submitted", `${fmt(s.assignments_submitted_pct)}%`], ["Late submissions", s.late_submissions],
    ["Projects completed", s.projects_completed], ["Project quality", fmt(s.project_quality_score)],
    ["LMS hours / week", fmt(s.lms_hours_per_week, 1)], ["Days since last login", s.days_since_last_login],
    ["Mock interview", fmt(s.mock_interview_score)], ["Resume score", fmt(s.resume_score)],
  ];
  const lineColor = staff ? RISK_COLOR[pr.risk_level] : "#1a82d4";
  const lms = (
    <Panel title="Weekly LMS Activity" aside={staff && p.features ? `trend ${p.features.activity_trend > 0 ? "+" : ""}${fmt(p.features.activity_trend, 1)} per week` : ""}>
      <ResponsiveContainer width="100%" height={210}>
        <AreaChart data={weekly} margin={{ top: 8, right: 8, left: -14, bottom: 0 }}>
          <defs><linearGradient id={`lms${gid}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={lineColor} stopOpacity={0.32} /><stop offset="100%" stopColor={lineColor} stopOpacity={0} /></linearGradient></defs>
          <XAxis dataKey="week" tickLine={false} axisLine={false} /><YAxis domain={[0, 100]} tickLine={false} axisLine={false} width={32} />
          <Tooltip /><Area type="monotone" dataKey="activity" name="Activity index" stroke={lineColor} strokeWidth={3} fill={`url(#lms${gid})`} dot={{ r: 3 }} activeDot={{ r: 5 }} />
        </AreaChart>
      </ResponsiveContainer>
    </Panel>
  );
  const record = (
    <Panel title="Learning Record">
      <dl className="facts">{metrics.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    </Panel>
  );
  return (
    <>
      <section className="ledger" aria-label="Predictions">
        <div><span>Predicted Final Score</span><strong>{fmt(pr.predicted_score)}</strong><small>out of 100</small></div>
        {staff && <div className={pr.risk_level === "high" ? "alert" : ""}><span>Engagement Risk</span><strong style={{ color: RISK_COLOR[pr.risk_level] }}>{pct(pr.risk_prob)}</strong><small>{titleCase(pr.risk_level)} · {titleCase(pr.segment)}</small></div>}
        <div><span>Placement Readiness</span><strong>{fmt(r.score)}</strong><small>{titleCase(r.band)} for {r.target_role}</small></div>
        {staff && <div><span>Placement Likelihood</span><strong>{pct(p.placement_probability)}</strong><small>from past cohorts at this level</small></div>}
      </section>

      <Panel title="How the Readiness Score Is Built" aside="each bar fills to the student's score; width shows the weight">
        <div className="ruler">
          {r.components.map((c) => (
            <div key={c.key} className="seg" style={{ flex: c.weight }}>
              <div className="seg-bar" title={`${c.label}: ${c.score}/100`}><div style={{ width: `${c.score}%` }} /></div>
              <b>{c.label}</b>
              <small>{fmt(c.score)} / 100 · {c.weight}% weight → <em>+{c.contribution}</em> pts</small>
            </div>
          ))}
        </div>
      </Panel>

      <div className="grid g-1-1">
        {staff && <Panel title="Why This Risk Level" aside="vs. a typical student">
          <ul className="drivers">
            {p.drivers.risk_drivers.map((d) => (
              <li key={d.feature}>
                <div><strong>{d.label}</strong><small>{fmt(d.value, 1)} (typical {fmt(d.cohort_median, 1)})</small></div>
                <span className={`chip ${d.impact > 0 ? "bad" : "good"}`}>{d.impact > 0 ? "Raises Risk" : "Lowers Risk"} {Math.abs(Math.round(d.impact * 100))} pts</span>
              </li>
            ))}
          </ul>
        </Panel>}
        {lms}
      </div>

      {record}
      <MentorFeedback sid={s.student_id} />
    </>
  );
}

function MentorFeedback({ sid }) {
  const { data } = useFetch(`/students/${sid}/assessments`);
  if (!data || !data.length) return null;
  const KIND = { project: "Project review", interview: "Mock interview", resume: "Resume review" };
  return (
    <Panel title="Mentor feedback" aside="latest reviews">
      <ul className="feed">
        {data.map((a) => (
          <li key={a.id}>
            <div><strong>{KIND[a.kind] ?? a.kind}{a.title && `: ${a.title}`}</strong><small>{a.created_at.replace("T", " ")} · {a.assessor}</small>{a.comments && <p>{a.comments}</p>}</div>
            <b>{fmt(a.score, 1)}</b>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

/* ------------------------------------------------------------------ skills + roles */
const STATUS_LABEL = { strong: "Meets target", developing: "Close", weak: "Weak", missing: "Missing" };

export function Skills({ p, setRole }) {
  const g = p.skill_gap;
  const radar = g.items.map((i) => ({ skill: i.label, You: i.score, Expected: i.required }));
  return (
    <>
      <div className="grid g-1-1">
        <Panel title={`Skill match for ${p.target_role}`} aside={<b className="big">{fmt(g.match)}%</b>}>
          <ResponsiveContainer width="100%" height={320}>
            <RadarChart data={radar} outerRadius="72%">
              <PolarGrid stroke="#d3dedf" /><PolarAngleAxis dataKey="skill" tick={{ fontSize: 11 }} /><PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
              <Radar name="Expected" dataKey="Expected" stroke="#9fb1b5" fill="#9fb1b5" fillOpacity={0.25} />
              <Radar name="You" dataKey="You" stroke={COLORS.teal} fill={COLORS.teal} fillOpacity={0.4} />
              <Legend /><Tooltip />
            </RadarChart>
          </ResponsiveContainer>
        </Panel>
        <Panel title="Best-fit roles" aside="click to target a role">
          <ul className="roles">
            {p.role_fits.slice(0, 6).map((r) => (
              <li key={r.role} className={r.role === p.target_role ? "on" : ""}>
                <button onClick={() => setRole(r.role)}>
                  <div><strong>{r.role}</strong><small>{r.top_gaps.length ? `Work on ${r.top_gaps.join(" & ")}` : "No major gaps"}</small></div>
                  <span>{fmt(r.fit)}%</span>
                </button>
                <Meter value={r.fit} />
              </li>
            ))}
          </ul>
        </Panel>
      </div>

      <Panel title="Skill gap detail" aside="sorted by priority (gap × importance)">
        <div className="table-wrap"><table>
          <thead><tr><th>Skill</th><th>You</th><th>Expected</th><th>Gap</th><th>Importance</th><th>Status</th></tr></thead>
          <tbody>{g.items.map((i) => (
            <tr key={i.skill}>
              <td><strong>{i.label}</strong></td>
              <td><div className="cellmeter"><Meter value={i.score} color={i.status === "strong" ? COLORS.green : COLORS.teal} /><span>{fmt(i.score)}</span></div></td>
              <td>{i.required}</td><td>{i.gap > 0 ? `−${fmt(i.gap)}` : "–"}</td>
              <td>{"●".repeat(i.weight)}<span className="faint">{"●".repeat(3 - i.weight)}</span></td>
              <td><span className={`chip st-${i.status}`}>{STATUS_LABEL[i.status]}</span></td>
            </tr>))}
          </tbody>
        </table></div>
      </Panel>

      <Panel title="Learning plan" aside="the three highest-priority gaps">
        {p.learning_plan.length ? (
          <div className="plan-grid">
            {p.learning_plan.map((l) => (
              <article key={l.skill} className="plan-card">
                <h4>{l.label}</h4>
                <p className="muted">{fmt(l.from)} → {l.to} expected</p>
                <ul>{l.topics.map((t) => <li key={t}>{t}</li>)}</ul>
                <p><strong>Build:</strong> {l.project}</p>
              </article>
            ))}
          </div>
        ) : <div className="state">No gaps for this role. Pick a stretch role to keep growing.</div>}
        <p className="muted proj"><strong>Capstone idea for {p.target_role}:</strong> {p.role_project}</p>
      </Panel>
    </>
  );
}

/* ------------------------------------------------------------------ AI plan */
function Plan({ sid, p, admin }) {
  const latest = useFetch(`/students/${sid}/recommendations`);
  const [fresh, setFresh] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [logged, setLogged] = useState({});
  const plan = fresh ?? latest.data;

  const generate = async () => {
    setBusy(true); setErr("");
    try { setFresh(await api.post(`/students/${sid}/recommendations`, { target_role: p.target_role })); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const log = async (r, idx) => {
    try {
      await api.post("/admin/interventions", { student_id: sid, category: r.category || "Plan", priority: r.priority, action: `${r.title}: ${r.action}`, note: r.reason });
      setLogged({ ...logged, [idx]: true });
    } catch (e) { setErr(e.message); }
  };

  return (
    <Panel title="Personalised plan" aside={<button className="btn primary" onClick={generate} disabled={busy}>{busy ? "Generating…" : plan ? "Refresh plan" : "Generate my plan"}</button>}>
      {err && <ErrorBox error={err} />}
      <AiNote />
      {!plan && !latest.loading && <div className="state">No plan yet. Generate one to get specific next steps based on {p.student.name.split(" ")[0]}’s data.</div>}
      {plan && (
        <>
          <div className="summary-box">
            <p>{plan.summary}</p>
            <small>{plan.source === "llm" ? "Written by the AI model from the student’s data" : "Built by the rule engine from the student’s data"} · target role {plan.target_role} · {plan.created_at?.replace("T", " ")}</small>
          </div>
          <ol className="recs">
            {plan.recommendations.map((r, i) => (
              <li key={i}>
                <div className="rec-head">
                  <span className={`badge prio-${r.priority}`}>{r.priority}</span>
                  <h4>{r.title}</h4>
                  <small>{r.category} · {r.timeframe}{r.audience === "mentor" ? " · mentor action" : ""}</small>
                </div>
                <p>{r.action}</p>
                <p className="muted"><em>Why:</em> {r.reason}</p>
                {admin && <button className="btn small" disabled={logged[i]} onClick={() => log(r, i)}>{logged[i] ? "Logged as intervention" : "Log as intervention"}</button>}
              </li>
            ))}
          </ol>
        </>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ assistant */
function Assistant({ sid, role }) {
  const chat = useFetch(`/students/${sid}/chat`);
  const [msgs, setMsgs] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [suggest, setSuggest] = useState([]);
  const end = useRef(null);
  useEffect(() => { if (chat.data) { setMsgs(chat.data.messages); setSuggest(chat.data.suggestions.slice(0, 4)); } }, [chat.data]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, busy]);

  const send = async (q) => {
    const message = (q ?? text).trim();
    if (!message || busy) return;
    setText(""); setBusy(true);
    setMsgs((m) => [...m, { role: "user", content: message }]);
    try {
      const out = await api.post(`/students/${sid}/assistant`, { message, target_role: role });
      setMsgs((m) => [...m, { role: "assistant", content: out.answer }]);
      setSuggest(out.suggestions);
    } catch (e) {
      setMsgs((m) => [...m, { role: "assistant", content: `Sorry, something went wrong: ${e.message}` }]);
    } finally { setBusy(false); }
  };

  return (
    <Panel title="Ask the assistant" aside={chat.data && <small className="muted">{chat.data.ai_provider === "ollama" ? "Local AI (Ollama)" : chat.data.llm_enabled ? `AI mode (${chat.data.ai_provider})` : "Offline mode (rule-based)"}</small>}>
      <AiNote />
      <div className="chat" aria-live="polite">
        {!msgs.length && <div className="state">Ask what to learn next, which skills to improve, or which project to build. Answers use this student’s own data.</div>}
        {msgs.map((m, i) => <div key={i} className={`bubble ${m.role}`}><RichText text={m.content} /></div>)}
        {busy && <div className="bubble assistant typing">Thinking…</div>}
        <div ref={end} />
      </div>
      <div className="chips">{suggest.map((s) => <button key={s} className="chip btn-chip" onClick={() => send(s)} disabled={busy}>{s}</button>)}</div>
      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a question…" maxLength={1000} aria-label="Your question" />
        <button className="btn primary" disabled={busy || !text.trim()}>Send</button>
      </form>
    </Panel>
  );
}

/* ------------------------------------------------------------------ what-if */
const LEVERS = [
  ["attendance_pct", "Attendance (%)", 30, 100, 1], ["assignments_submitted_pct", "Assignments submitted (%)", 20, 100, 1],
  ["lms_hours_per_week", "LMS hours / week", 0, 20, 0.5], ["days_since_last_login", "Days since last login", 0, 30, 1],
  ["late_submissions", "Late submissions", 0, 15, 1], ["projects_completed", "Projects completed", 0, 6, 1],
];

function WhatIf({ sid, p }) {
  const base = Object.fromEntries(LEVERS.map(([k]) => [k, p.student[k]]));
  const [vals, setVals] = useState(base);
  const [res, setRes] = useState(null);
  const [err, setErr] = useState("");
  const changed = LEVERS.some(([k]) => vals[k] !== base[k]);

  useEffect(() => {
    if (!changed) { setRes(null); return; }
    const t = setTimeout(() => {
      api.post(`/students/${sid}/what-if`, { changes: vals, target_role: p.target_role }).then(setRes).catch((e) => setErr(e.message));
    }, 350);
    return () => clearTimeout(t);
  }, [vals]); // eslint-disable-line

  const Delta = ({ label, before, after, fmtv, goodWhen }) => {
    const d = after - before, good = goodWhen === "up" ? d > 0 : d < 0;
    return (
      <div className="stat">
        <span>{label}</span>
        <strong>{fmtv(before)} → {fmtv(after)}</strong>
        <small className={Math.abs(d) < 1e-9 ? "" : good ? "good-text" : "bad-text"}>{d > 0 ? "+" : ""}{label.includes("risk") ? `${(d * 100).toFixed(1)} pts` : d.toFixed(1)}</small>
      </div>
    );
  };

  return (
    <div className="grid g-1-1">
      <Panel title="Try a change" aside={<button className="btn small" onClick={() => setVals(base)} disabled={!changed}>Reset</button>}>
        <p className="muted">Move the sliders to see how better habits would change the model’s predictions.</p>
        <div className="sliders">
          {LEVERS.map(([k, label, min, max, step]) => (
            <label key={k} className="slider">
              <span>{label}<b>{vals[k]}{vals[k] !== base[k] && <small> (now {base[k]})</small>}</b></span>
              <input type="range" min={min} max={max} step={step} value={vals[k]} onChange={(e) => setVals({ ...vals, [k]: Number(e.target.value) })} />
            </label>
          ))}
        </div>
      </Panel>
      <Panel title="Predicted effect">
        {err && <ErrorBox error={err} />}
        {!res ? <div className="state">Change a slider to see the effect on predicted score, risk and placement readiness.</div> : (
          <div className="stats vertical">
            <Delta label="Predicted score" before={res.before.predicted_score} after={res.after.predicted_score} fmtv={(x) => fmt(x, 1)} goodWhen="up" />
            <Delta label="Engagement risk" before={res.before.risk_prob} after={res.after.risk_prob} fmtv={pct} goodWhen="down" />
            <Delta label="Readiness" before={res.readiness_before} after={res.readiness_after} fmtv={(x) => fmt(x, 1)} goodWhen="up" />
            <p className="muted">Readiness band after the change: <strong>{titleCase(res.readiness_band_after)}</strong>. This is a model estimate, not a guarantee.</p>
          </div>
        )}
      </Panel>
    </div>
  );
}

/* ------------------------------------------------------------------ job match */
export function JobMatch({ sid }) {
  const [title, setTitle] = useState("");
  const [jd, setJd] = useState("");
  const [resume, setResume] = useState("");
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const hist = useFetch(`/students/${sid}/job-matches`, [res]);

  const [reading, setReading] = useState("");
  const [shot, setShot] = useState(null);          // screenshot of the job posting: { url, name }
  const [ocr, setOcr] = useState(null);            // 0-100 while the text is being read from the image
  const [shotNote, setShotNote] = useState("");
  useEffect(() => () => { if (shot) URL.revokeObjectURL(shot.url); }, [shot]);
  const readShot = async (e) => {
    const input = e.target;
    const f = input.files?.[0];
    if (!f) return;
    setErr(""); setShotNote("");
    if (!/\.(png|jpe?g)$/i.test(f.name) || (f.type && !/^image\/(png|jpeg)$/.test(f.type))) { setErr("Upload a .png or .jpeg image."); input.value = ""; return; }
    if (f.size > 8 * 1024 * 1024) { setErr("The image is larger than 8 MB."); input.value = ""; return; }
    setShot({ url: URL.createObjectURL(f), name: f.name });
    setOcr(0);
    try {
      const { createWorker } = await import("tesseract.js");   // text is read in your browser; the image is not uploaded anywhere
      const worker = await createWorker("eng", 1, { logger: (m) => { if (m.status === "recognizing text") setOcr(Math.round(m.progress * 100)); } });
      const { data } = await worker.recognize(f);
      await worker.terminate();
      const text = (data.text || "").replace(/[ \t]+/g, " ").replace(/\n{3,}/g, "\n\n").trim();
      if (text.length < 20) setErr("No readable text was found in this image. Try a sharper, larger screenshot, or paste the text.");
      else { setJd(text.slice(0, 20000)); setShotNote("Text was read from your screenshot. Check it and fix any mistakes before analysing."); }
    } catch {
      setErr("Could not read text from the image. The reader needs an internet connection the first time it runs. You can paste the text instead.");
    } finally { setOcr(null); input.value = ""; }
  };
  const readFile = (setter) => async (e) => {
    const input = e.target;
    const f = input.files?.[0];
    if (!f) return;
    setErr("");
    if (!/\.(txt|md|pdf|docx)$/i.test(f.name)) {
      setErr(/\.doc$/i.test(f.name) ? "Old .doc files cannot be read. Save the document as .docx or PDF and upload that." : "Upload a .txt, .pdf or .docx file, or paste the text.");
      input.value = ""; return;
    }
    if (f.size > 5 * 1024 * 1024) { setErr("The file is larger than 5 MB."); input.value = ""; return; }
    setReading(f.name);
    try {
      if (/\.(txt|md)$/i.test(f.name)) setter((await f.text()).slice(0, 20000));
      else {
        const bytes = new Uint8Array(await f.arrayBuffer());
        let bin = "";
        for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        const r = await api.post("/documents/extract-text", { filename: f.name, content_base64: btoa(bin) });
        setter(r.text);
        if (r.truncated) setErr("The file is long, so only the first 20,000 characters were used.");
      }
    } catch (e2) { setErr(e2.message); } finally { setReading(""); input.value = ""; }
  };

  const analyse = async () => {
    setBusy(true); setErr("");
    try { setRes(await api.post(`/students/${sid}/job-match`, { job_title: title, job_description: jd, resume_text: resume })); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const color = (n) => (n >= 75 ? COLORS.green : n >= 55 ? COLORS.teal : n >= 35 ? COLORS.amber : COLORS.madder);

  return (
    <>
      <Panel title="Check your resume against a job" aside="paste text, or upload a .txt, .pdf, .docx file or a screenshot of the job posting">
        <AiNote />
        <label className="field"><span>Job title (optional)</span><input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={160} placeholder="e.g. Junior Data Scientist, Acme Corp" /></label>
        <div className="grid g-1-1 tight">
          <label className="field"><span>Job description <label className="filelink">upload .txt, .pdf or .docx<input type="file" accept=".txt,.md,.pdf,.docx" onChange={readFile(setJd)} /></label><label className="filelink">or a .png / .jpeg image<input type="file" accept="image/png,image/jpeg,.png,.jpg,.jpeg" onChange={readShot} /></label></span>
            <textarea rows={11} value={jd} onChange={(e) => setJd(e.target.value)} maxLength={20000} placeholder="Paste the full job posting: responsibilities, requirements, nice-to-haves." /></label>
          <label className="field"><span>Your resume <label className="filelink">upload .txt, .pdf or .docx<input type="file" accept=".txt,.md,.pdf,.docx" onChange={readFile(setResume)} /></label></span>
            <textarea rows={11} value={resume} onChange={(e) => setResume(e.target.value)} maxLength={20000} placeholder="Paste your resume text, including skills, projects and education." /></label>
        </div>
        {shot && (
          <figure className="jd-shot">
            <img src={shot.url} alt={`Screenshot of the job posting: ${shot.name}`} />
            <figcaption><strong>{shot.name}</strong>
              {ocr != null ? <span role="status">Reading text from the image… {ocr}%</span> : shotNote ? <span>{shotNote}</span> : <span>The text could not be filled in automatically.</span>}
              <button type="button" className="btn" onClick={() => { setShot(null); setShotNote(""); }}>Remove image</button></figcaption>
          </figure>
        )}
        {reading && <p className="muted" role="status">Reading {reading}…</p>}
        {err && <ErrorBox error={err} />}
        <div className="actions"><button className="btn primary" onClick={analyse} disabled={busy || jd.trim().length < 40 || resume.trim().length < 80}>{busy ? "Analysing…" : "Check compatibility"}</button>
          <small>{jd.trim().length < 40 || resume.trim().length < 80 ? "Paste both texts to continue." : "Ready."}</small></div>
      </Panel>

      {res && (
        <>
          <section className="ledger" aria-label="Compatibility result">
            <div><span>Compatibility</span><strong style={{ color: color(res.score) }}>{fmt(res.score)}</strong><small>{res.verdict}{res.job_title && ` · ${res.job_title}`}</small></div>
            {res.components.filter((c) => c.score !== null).map((c) => (
              <div key={c.label}><span>{c.label} <em className="w">({c.weight}%)</em></span><strong>{fmt(c.score)}</strong></div>
            ))}
          </section>

          <Panel title="Feedback" aside={res.source === "llm" ? "written by the AI model from your texts" : "rule-based analysis"}>
            {res.ai_summary && <div className="summary-box"><p>{res.ai_summary}</p></div>}
            <ul className="bullets">{res.feedback.map((f, i) => <li key={i}>{f}</li>)}</ul>
          </Panel>

          <div className="grid g-1-1">
            <Panel title="Skills you match" aside={`${res.matched.length} found in both`}>
              <div className="tagwrap">{res.matched.map((m) => <span key={m.skill} className="tag ok" title={m.level}>{m.skill}{m.level === "preferred" && <small> preferred</small>}</span>)}
                {!res.matched.length && <span className="muted">None of the job’s skills were found on your resume.</span>}</div>
              {res.extras.length > 0 && <p className="muted proj">Also on your resume: {res.extras.join(", ")}</p>}
            </Panel>
            <Panel title="Gaps to close" aside={`${res.missing.length} missing`}>
              <div className="tagwrap">{res.missing.map((m) => (
                <span key={m.skill} className={`tag ${m.level === "required" ? "bad" : "warn"}`}>{m.skill}<small> {m.level}{m.assessed !== null && ` · assessed ${fmt(m.assessed)}`}</small></span>))}
                {!res.missing.length && <span className="muted">No gaps found against this posting.</span>}</div>
            </Panel>
          </div>

          <Panel title="Recommendations">
            <ol className="recs">
              {res.recommendations.map((r, i) => (
                <li key={i}>
                  <div className="rec-head"><span className={`badge prio-${r.priority}`}>{r.priority}</span><h4>{r.title}</h4><small>{r.category}</small></div>
                  <p>{r.action}</p><p className="muted"><em>Why:</em> {r.reason}</p>
                </li>
              ))}
            </ol>
          </Panel>

          <Panel title="Resume checks" aside={`${res.stats.resume_words} words`}>
            <ul className="checks">{res.resume_checks.map((c) => (
              <li key={c.key} className={c.ok ? "pass" : "fail"}><b aria-hidden="true">{c.ok ? "✓" : "✗"}</b><div><strong>{c.label}</strong>{!c.ok && <small>{c.tip}</small>}</div></li>))}</ul>
          </Panel>
        </>
      )}

      {hist.data?.length > 0 && (
        <Panel title="Previous checks">
          <ul className="feed">{hist.data.map((h) => <li key={h.id}><div><strong>{h.job_title}</strong><small>{h.created_at.replace("T", " ")} · {h.verdict}</small></div><b>{fmt(h.score)}</b></li>)}</ul>
        </Panel>
      )}
    </>
  );
}


/* ------------------------------------------------------------------ mentor notes (staff only; never sent to students) */
function Notes({ sid }) {
  const list = useFetch(`/students/${sid}/notes`);
  const [note, setNote] = useState("");
  const [due, setDue] = useState("");
  const [err, setErr] = useState("");
  const add = async (e) => {
    e.preventDefault(); setErr("");
    try { await api.post(`/students/${sid}/notes`, { note, follow_up_on: due || null }); setNote(""); setDue(""); list.reload(); } catch (e2) { setErr(e2.message); }
  };
  const done = async (n) => { await api.patch(`/notes/${n.id}`, { status: "done" }); list.reload(); };
  return (
    <Panel title="Mentor notes & follow-ups" aside="Internal – students cannot see these">
      <form className="filters wrap" onSubmit={add}>
        <label className="field grow"><span>Note</span><input required maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="What did you discuss or agree?" /></label>
        <label className="field"><span>Follow up on</span><input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
        <button className="btn primary">Add note</button>
      </form>
      {err && <div className="state error" role="alert">{err}</div>}
      <ul className="plain">{(list.data ?? []).map((n) => <li key={n.id}>{n.note}<small>{n.author} · {n.created_at.replace("T", " ")}{n.follow_up_on ? ` · follow up ${n.follow_up_on}` : ""} {n.status === "open" && n.follow_up_on && <button className="btn small" onClick={() => done(n)}>Mark done</button>}{n.status === "done" && " · done"}</small></li>)}</ul>
      {list.data?.length === 0 && <small>No notes yet.</small>}
    </Panel>
  );
}

/* ------------------------------------------------------------------ common-schema profile (CSV / LMS students) */
export function LeanProfile({ p, staff }) {
  const { user } = useAuth();
  const s = p.student;
  const r = p.readiness;
  const val = (v, suf = "") => (v === null || v === undefined ? "Unknown" : `${v}${suf}`);
  return (
    <>
      {staff && <Link to="/students" className="link back">All students</Link>}
      <header className="page-head"><div><h1>{s.name}</h1><p className="muted">{s.student_id} · {s.course} · {s.cohort}{p.cohort_info?.duration_months ? ` (${p.cohort_info.duration_months} months)` : ""} · source {p.data_source}</p></div>
        {user.role === "mentor" && <Link className="btn" to={`/mentor?student=${s.student_id}`}>Add mentor assessment</Link>}</header>
      <section className="ledger" aria-label="Summary">
        <div><span>Placement Readiness</span><strong>{val(r.overall)}</strong><small>{titleCase(r.band)}</small></div>
        <div><span>Technical</span><strong>{val(r.technical)}</strong></div>
        <div><span>Aptitude</span><strong>{val(r.aptitude)}</strong></div>
        <div><span>Communication</span><strong>{val(r.communication)}</strong></div>
        {staff && p.risk && <div className={p.risk.level === "high" ? "alert" : ""}><span>Risk level</span><strong>{p.risk.level}</strong><small>{p.risk.level === "unknown" ? p.risk.note : `${Math.round(p.risk.completeness * 100)}% of data available`}</small></div>}
      </section>
      <Panel title="Skills against the benchmark of 70" aside="Unknown scores are shown as unknown, not zero">
        <div className="table-wrap"><table><thead><tr><th>Skill</th><th>Score</th><th>Gap</th><th>Status</th></tr></thead><tbody>
          {p.skills.map((g) => <tr key={g.skill}><td>{g.skill}</td><td>{val(g.score)}</td><td>{val(g.gap)}</td><td><span className={`chip ${g.status === "below benchmark" ? "st-warn" : g.status === "unknown" ? "" : "st-ok"}`}>{g.status}</span></td></tr>)}</tbody></table></div>
        {!staff && p.focus_areas?.length > 0 && <p style={{ marginTop: 10 }}>Good places to focus next: <strong>{p.focus_areas.join(", ")}</strong>.</p>}
      </Panel>
      {staff && p.risk?.factors?.length > 0 && (
        <Panel title="What contributes to the risk level" aside={`model ${p.model_version}`}>
          <ul className="drivers">{p.risk.factors.map((f) => <li key={f.factor}><div><strong>{f.factor}</strong><small>{f.value}% · weight {Math.round(f.weight * 100)}%</small></div><span className={`chip ${f.direction === "raises risk" ? "bad" : "good"}`}>{f.direction}</span></li>)}</ul>
          <small>A support signal for a mentor to review – not a decision about the student.</small>
        </Panel>
      )}
      {user.role === "mentor" && <FeedbackSender sid={s.student_id} />}
      {staff && <Notes sid={s.student_id} />}
    </>
  );
}

/** Student page: Job Match (kept for old links; the dashboard now shows it in a tab). */
export function JobMatchPage() {
  const { user } = useAuth();
  return (
    <>
      <section className="sec page-top"><div className="wrap"><h1>Job Match</h1></div></section>
      <section className="sec"><div className="wrap"><JobMatch sid={user.student_id} /></div></section>
    </>
  );
}

/* ------------------------------------------------------------------ feedback a mentor sends to the student (students can read it; admins do not write to students) */
function FeedbackSender({ sid }) {
  const list = useFetch(`/students/${sid}/feedback`);
  const [text, setText] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { await api.post(`/students/${sid}/feedback`, { message: text }); setText(""); list.reload(); } catch (e2) { setErr(e2.message); }
    setBusy(false);
  };
  return (
    <Panel title="Send feedback to the student" aside="The student sees this on their dashboard">
      <form onSubmit={send} className="fb-form">
        <label className="field grow"><span>Your message</span>
          <textarea required rows={3} maxLength={1500} value={text} onChange={(e) => setText(e.target.value)} placeholder="Share encouragement, what went well, and what to work on next…" /></label>
        <button className="btn primary" disabled={busy || !text.trim()}>{busy ? "Sending…" : "Send feedback"}</button>
      </form>
      {err && <div className="state error" role="alert">{err}</div>}
      <ul className="plain">{(list.data?.messages ?? []).slice(0, 5).map((f) => <li key={f.id}>{f.message}<small>{f.author} · {f.created_at.replace("T", " ")}</small></li>)}</ul>
      {list.data?.messages?.length === 0 && <small>No feedback sent yet.</small>}
    </Panel>
  );
}
