import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CompareBars, Gauge, HEALTH, HealthDonut, SkillGapBars, StatusTrend, healthParts } from "../components/charts";
import FilterBar from "../components/FilterBar";
import { BAND_COLORS, titleCase } from "../format";
import { api, qs } from "../api";
import { useAuth } from "../auth";
import { Async, Kpi, NoData, changeOf } from "../components/ent";
import { Panel, useFetch } from "../components/ui";
import { useFilters } from "../filters";
import { Icon } from "../icons";

const initials = (n) => n.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();
const LEVEL_TEXT = { high: ["High Risk", "st-bad"], medium: ["Watchlist", "st-warn"], low: ["On Track", "st-ok"] };

function Hero({ title }) {
  return <header className="dash-hero"><h1>{title}</h1></header>;
}

/** Students needing attention: avatar, reasons and a risk pill. Clicking opens the student's profile. */
function AlertList({ rows, limit = 4 }) {
  if (!rows.length) return <NoData text="No students are flagged right now." />;
  return (
    <ul className="alerts">
      {rows.slice(0, limit).map((a) => {
        const [text, cls] = LEVEL_TEXT[a.risk_level] ?? [titleCase(a.risk_level), ""];
        return (
          <li key={a.student_id}>
            <span className="avatar" aria-hidden="true">{initials(a.name)}</span>
            <div><Link className="link" to={`/students/${a.student_id}`}><strong>{a.name}</strong></Link><small>{a.reasons.length ? a.reasons.slice(0, 2).join(" · ") : `${a.student_id} · ${a.cohort ?? "No Cohort"}`}</small></div>
            {(a.marks != null || a.attendance != null) && <span className="al-m" title="Average marks · attendance">{a.marks != null && <b>{Math.round(a.marks)}%</b>}{a.attendance != null && <i>{Math.round(a.attendance)}% att.</i>}</span>}
            <span className={`chip ${cls}`}>{text}</span>
          </li>
        );
      })}
    </ul>
  );
}

function Insights({ insights, cohortId, className = "" }) {
  const [q, setQ] = useState("");
  const [ans, setAns] = useState(null);
  const [busy, setBusy] = useState(false);
  const ask = async (e) => {
    e.preventDefault(); if (!q.trim()) return;
    setBusy(true);
    try { setAns(await api.post(`/analytics/ask${qs({ cohort_id: cohortId })}`, { question: q })); } catch (err) { setAns({ answer: err.message }); } finally { setBusy(false); }
  };
  const icon = { high: "TriangleAlert", medium: "Info", low: "TrendingUp" };
  return (
    <Panel className={className} title="Top Insights" icon="Lightbulb" aside={<span className="chip st-info">Rule-Based</span>}>
      {insights.length ? <ul className="insights">{insights.slice(0, 3).map((i) => (
        <li key={i.id} className={i.severity}><Icon name={icon[i.severity] ?? "Lightbulb"} size={16} /><div><strong>{i.title}</strong><small>{i.detail}</small></div></li>
      ))}</ul> : <NoData text="Nothing notable in the current data." />}
      <form className="ask" onSubmit={ask}>
        <input aria-label="Ask a question about your data" placeholder="Ask AI, e.g. Who is high risk?" value={q} onChange={(e) => setQ(e.target.value)} maxLength={300} />
        <button className="btn primary" disabled={busy}>{busy ? "…" : "Ask"}</button>
      </form>
      {ans && <div className="answer">{ans.answer}</div>}
    </Panel>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const { cohortId, cohortName, course, weeks } = useFilters();
  const nav = useNavigate();
  const mentor = user.role === "mentor";
  const first = user.role === "admin" ? "Admin" : user.name.split(" ")[0];
  const state = useFetch(`/analytics/overview${qs({ cohort_id: cohortId, course, weeks })}`);
  const life = useFetch(`/manage/summary${qs({ course, cohort_id: cohortId })}`).data;   // live counts from the database
  const skills = useFetch(`/analytics/skills${qs({ cohort_id: cohortId, course })}`).data;
  const mine = useFetch(mentor ? "/mentors" : null).data?.[0];
  const follow = useFetch(mentor ? "/mentor-followups" : null).data ?? { open: [], done: [] };
  // clicking a KPI, a slice or a legend row opens the student list with the same filters plus the clicked category
  const toStudents = (extra = {}) => `/students${qs({ course, cohort: cohortName, ...extra })}`;

  return (
    <div className="platform">
      <section className="cmd">
        <Hero title={`${mentor ? "Hello" : "Welcome"}, ${first}!`} />
      {mentor && mine?.courses?.length > 0 && <div className="chips course-chips" aria-label="Your courses"><span className="muted">Your Courses:</span>{mine.courses.map((c) => <span key={c} className="chip st-info">{c}</span>)}</div>}
        <FilterBar />
      </section>
      <Async state={state} empty={(d) => d.summary.students === 0 && !life?.total}>
        {(d) => {
          const s = d.summary;
          const { parts, total: scored } = healthParts(d.risk_distribution);
          const bands = d.readiness_bands.filter((b) => b.band !== "Insufficient data");
          const bandTotal = bands.reduce((a, b) => a + b.count, 0);
          const ready = bands.find((b) => b.band === "Placement ready")?.count ?? 0;
          const onTrackPct = parts[0].pct;
          // real weekly series from the dashboard's own trend data (activity proxy: see the note under the trend chart)
          const weekly = d.status_trend ?? [];
          const activeSeries = weekly.map((w) => w.students), riskSeries = weekly.map((w) => w.at_risk);
          const activeNote = `Students with LMS activity each week, last ${weekly.length} weeks`;
          const riskNote = `Share of students with unusually low weekly LMS activity, last ${weekly.length} weeks`;
          const gapPanel = (
            <Panel className={mentor ? "s6" : "s12"} title="Skill Gap Analysis" icon="Target" aside={<Link className="link" to="/skills">Full Analysis</Link>}>
              <SkillGapBars target={skills?.benchmark ?? 70} items={(skills?.skills ?? []).map((k) => ({ label: titleCase(k.skill), score: k.avg, extra: k.pct_below != null ? `${k.pct_below}% of students are below the target` : undefined }))
                .sort((a, b) => (a.score ?? 101) - (b.score ?? 101))} />
            </Panel>
          );
          return (
            <>
              <div className={`kpis ${mentor ? "four" : "four"}`}>
                <Kpi icon="Users" label={mentor ? "My Students" : "Total Students"} accent="blue" value={life?.total ?? s.students} note={life?.pending ? `${life.pending} pending activation` : undefined} to={toStudents()} />
                {!mentor && <Kpi icon="UserCheck" label="Active Students" accent="teal" value={life?.active ?? "–"} to="/manage/students?status=active" spark={activeSeries} change={changeOf(activeSeries)} sparkLabel={activeNote} />}
                <Kpi icon="TriangleAlert" label="At Risk" accent="red" value={s.high_risk} to={toStudents({ risk: "high" })} spark={riskSeries} change={changeOf(riskSeries, { points: true, goodWhen: "down" })} sparkLabel={riskNote} />
                {mentor && <Kpi icon="CircleCheck" label="On Track" accent="green" value={s.low_risk} to={toStudents({ risk: "low" })} />}
                {mentor
                  ? <Kpi icon="Activity" label="Engagement" accent="violet" value={s.avg_engagement.value ?? "–"} note="Average score" />
                  : <Kpi icon="Star" label="Ready for Placement" accent="amber" value={s.placement_ready} note={bandTotal ? `${Math.round((ready / bandTotal) * 100)}% of scored students` : undefined} to={toStudents({ band: "Placement ready" })} />}
              </div>

              {mentor ? (
                <>
                  <div className="dgrid">
                  <Panel className="s7" title="My Students' Performance" icon="BarChart3" aside="Compared with the institution average">
                    <CompareBars data={d.compare} />
                  </Panel>
                  <Panel className="s5" title="Learning Progress" icon="Gauge"><Gauge value={scored ? Math.round(onTrackPct) : null} label="On Track" caption={`${s.low_risk} of ${scored} scored students`} breakdown={parts.map((p) => ({ name: p.name, count: p.count, pct: p.pct, color: HEALTH[p.key] }))} /></Panel>
                  <Panel className="s6" title="Students Needing Attention" icon="TriangleAlert" aside={<Link className="link" to={toStudents({ risk: "high" })}>View All</Link>}><AlertList rows={d.attention} /></Panel>
                  {gapPanel}
                  <Insights className="s7" insights={d.insights} cohortId={cohortId} />
                    <Panel className="s5" title="Upcoming Follow-Ups" icon="CalendarClock" aside={<Link className="link" to="/follow-ups">View All</Link>}>
                      {follow.open.length ? <ul className="upcoming">{follow.open.slice(0, 4).map((f) => (
                        <li key={f.id}><Icon name="CalendarClock" size={16} /><div><strong>{f.student_name}</strong><small>{f.note.length > 70 ? `${f.note.slice(0, 70)}…` : f.note}</small><small>{f.overdue ? "Overdue · " : "Due "}{f.due_on}</small></div></li>
                      ))}</ul> : follow.done.length ? <NoData text="All follow-ups are done." /> : <NoData text="No follow-ups scheduled." />}
                    </Panel>
                  </div>
                </>
              ) : (
                <>
                  <div className="dgrid">
                    <Panel className="s5" title="Students Performance Overview" icon="PieChart" aside="Click a slice to open the list">
                      <HealthDonut items={d.risk_distribution} onPick={(level) => nav(toStudents({ risk: level }))} />
                    </Panel>
                    <Panel className="s7" title={`Trend (Last ${d.status_trend.length || weeks} Weeks)`} icon="TrendingUp">
                      <StatusTrend data={d.status_trend} />
                    </Panel>
                    <Panel className="s4 alertp" title="Risk Alerts" icon="TriangleAlert" aside={<Link className="link" to={toStudents({ risk: "high" })}>View All</Link>}><AlertList rows={d.attention} limit={5} /></Panel>
                    <Panel className="s4" title="Placement Readiness" icon="Gauge" aside={<Link className="link" to="/placement">Details</Link>}>
                      <Gauge value={bandTotal ? Math.round((ready / bandTotal) * 100) : null} label="Placement Ready" caption={`${ready} of ${bandTotal} scored students are ready for placement`}
                        breakdown={[...bands].reverse().map((b) => ({ name: titleCase(b.band), count: b.count, pct: b.pct, color: BAND_COLORS[b.band] ?? "#8a9aa1" }))} />
                    </Panel>
                    <Insights className="s4" insights={d.insights} cohortId={cohortId} />
                    {gapPanel}
                    <Panel className="s12" title="Quick Actions" icon="Zap">
                      <div className="quick">
                        <Link to="/reports"><Icon name="FileText" size={16} /> View Reports</Link>
                        <Link to={toStudents({ risk: "high" })}><Icon name="TriangleAlert" size={16} /> Review At-Risk Students</Link>
                        <Link to="/manage/students"><Icon name="UserCog" size={16} /> Manage Students</Link>
                        <Link to="/data-import"><Icon name="Upload" size={16} /> Import Students</Link>
                      </div>
                    </Panel>
                  </div>
                </>
              )}
            </>
          );
        }}
      </Async>
    </div>
  );
}
