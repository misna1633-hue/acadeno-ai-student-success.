import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, PolarAngleAxis, PolarGrid, Radar, RadarChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";
import { qs } from "../api";
import { Async, Kpi, NoData, PageHead } from "../components/ent";
import FilterBar from "../components/FilterBar";
import { titleCase } from "../format";
import { Panel, useFetch } from "../components/ui";
import { useFilters } from "../filters";

const tip = { contentStyle: { background: "var(--surface)", border: "1px solid var(--rule)", borderRadius: 8, color: "var(--ink)" } };
const axis = { tick: { fontSize: 11, fill: "var(--muted)" } };
const grid = <CartesianGrid strokeDasharray="3 3" stroke="var(--rule)" />;
const StudentLink = ({ r, children }) => <Link className="link" to={`/students/${r.student_id}`}><strong>{children ?? r.name}</strong></Link>;
const val = (v, suffix = "") => (v === null || v === undefined ? "–" : `${v}${suffix}`);

export function Academic() {
  const { cohortId, course } = useFilters();
  const s = useFetch(`/analytics/academic${qs({ cohort_id: cohortId, course })}`);
  return (
    <>
      <PageHead title="Academic Performance" sub="Marks and attendance. Unknown values are excluded, never counted as zero." />
      <FilterBar />
      <Async state={s} empty={(d) => d.by_cohort.length === 0}>
        {(d) => (
          <>
            <div className="kpis"><Kpi icon="BookOpenCheck" label="Average marks" value={val(d.avg_marks.value)} note={`n=${d.avg_marks.n}`} /><Kpi icon="CalendarCheck" label="Average attendance" value={val(d.avg_attendance.value, "%")} note={`n=${d.avg_attendance.n}`} /></div>
            <div className="charts">
              <Panel title="Marks Distribution"><ResponsiveContainer width="100%" height={240}><BarChart data={d.marks_distribution}>{grid}<XAxis dataKey="range" {...axis} /><YAxis allowDecimals={false} {...axis} /><Tooltip {...tip} /><Bar dataKey="count" fill="#1a82d4" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></Panel>
              <Panel title="Attendance Distribution"><ResponsiveContainer width="100%" height={240}><BarChart data={d.attendance_distribution}>{grid}<XAxis dataKey="range" {...axis} /><YAxis allowDecimals={false} {...axis} /><Tooltip {...tip} /><Bar dataKey="count" fill="#d69a22" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></Panel>
            </div>
            <Panel title="By Cohort"><div className="table-wrap"><table><thead><tr><th>Cohort</th><th>Students</th><th>Attendance</th><th>Marks</th><th>High risk</th></tr></thead><tbody>
              {d.by_cohort.map((c) => <tr key={c.cohort}><td>{c.cohort}</td><td>{c.students}</td><td>{val(c.attendance, "%")}</td><td>{val(c.marks)}</td><td>{c.high_risk}</td></tr>)}</tbody></table></div></Panel>
            <Panel title="Lowest Marks (Below 50)">{d.low_performers.length ? <ul className="plain">{d.low_performers.map((r) => <li key={r.student_id}><StudentLink r={r} /> – marks {r.marks}, attendance {val(r.attendance, "%")}</li>)}</ul> : <NoData text="No students below 50." />}</Panel>
          </>
        )}
      </Async>
    </>
  );
}

export function Engagement() {
  const { cohortId, course, weeks } = useFilters();
  const s = useFetch(`/analytics/engagement${qs({ cohort_id: cohortId, course, weeks })}`);
  return (
    <>
      <PageHead title="Engagement Monitoring" sub="LMS logins and learning activity. Engagement level: low < 35, moderate < 65, high otherwise (relative to 20 logins and 150 events per 30 days)." />
      <FilterBar />
      <Async state={s}>
        {(d) => (
          <>
            <div className="kpis"><Kpi icon="Activity" label="Average engagement" value={val(d.avg_engagement.value)} note={`n=${d.avg_engagement.n}`} /><Kpi icon="MoonStar" label="Inactive 14+ days" value={d.inactive.length} tone={d.inactive.length ? "warn" : "ok"} /></div>
            <div className="charts">
              <Panel title="Engagement Levels"><ResponsiveContainer width="100%" height={240}><BarChart data={d.levels}>{grid}<XAxis dataKey="level" tickFormatter={titleCase} {...axis} /><YAxis allowDecimals={false} {...axis} /><Tooltip {...tip} /><Bar dataKey="count" radius={[4, 4, 0, 0]}>{d.levels.map((l) => <Cell key={l.level} fill={{ high: "#1f8a57", moderate: "#d69a22", low: "#c0344f", unknown: "#8a9aa1" }[l.level]} />)}</Bar></BarChart></ResponsiveContainer></Panel>
              <Panel title="Weekly Trend">{d.trend.length ? <ResponsiveContainer width="100%" height={240}><LineChart data={d.trend}>{grid}<XAxis dataKey="week" {...axis} /><YAxis {...axis} /><Tooltip {...tip} /><Legend /><Line dataKey="logins" name="Logins" stroke="#1a82d4" dot={false} /><Line dataKey="activity" name="Activity" stroke="#d69a22" dot={false} /></LineChart></ResponsiveContainer> : <NoData text="No weekly history yet." />}</Panel>
            </div>
            <Panel title="Inactive Students">{d.inactive.length ? <ul className="plain">{d.inactive.map((r) => <li key={r.student_id}><StudentLink r={r} /> – {r.days_inactive} days since last activity</li>)}</ul> : <NoData text="Everyone has been active in the last 14 days." />}</Panel>
          </>
        )}
      </Async>
    </>
  );
}

export function Skills() {
  const { cohortId, course } = useFilters();
  const s = useFetch(`/analytics/skills${qs({ cohort_id: cohortId, course })}`);
  return (
    <>
      <PageHead title="Skill Analytics" sub="Six categories against a benchmark of 70." />
      <FilterBar />
      <Async state={s}>
        {(d) => (
          <>
            <div className="charts">
              <Panel title="Average by Skill"><ResponsiveContainer width="100%" height={280}><RadarChart data={d.skills.map((x) => ({ ...x, avg: x.avg ?? 0 }))}><PolarGrid stroke="var(--rule)" /><PolarAngleAxis dataKey="skill" tick={{ fontSize: 11, fill: "var(--muted)" }} /><Radar dataKey="avg" name="Average" stroke="#1a82d4" fill="#1a82d4" fillOpacity={0.35} /><Radar dataKey="benchmark" name="Benchmark" stroke="#d69a22" fill="none" strokeDasharray="4 3" /><Tooltip {...tip} /><Legend /></RadarChart></ResponsiveContainer></Panel>
              <Panel title="% of Students Below Benchmark"><ResponsiveContainer width="100%" height={280}><BarChart data={d.skills.filter((x) => x.pct_below !== null)} layout="vertical">{grid}<XAxis type="number" domain={[0, 100]} {...axis} /><YAxis type="category" dataKey="skill" width={110} {...axis} /><Tooltip {...tip} /><ReferenceLine x={50} stroke="var(--muted)" strokeDasharray="3 3" /><Bar dataKey="pct_below" name="% below" fill="#c0344f" radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></Panel>
            </div>
            <Panel title="Detail"><div className="table-wrap"><table><thead><tr><th>Skill</th><th>Average</th><th>Students with a score</th><th>Gap to benchmark</th><th>% below</th></tr></thead><tbody>
              {d.skills.map((x) => <tr key={x.skill}><td>{x.skill}</td><td>{val(x.avg)}</td><td>{x.n}</td><td>{val(x.gap)}</td><td>{val(x.pct_below, "%")}</td></tr>)}</tbody></table></div><small>{d.note}</small></Panel>
          </>
        )}
      </Async>
    </>
  );
}

export function Placement() {
  const { cohortId, course } = useFilters();
  const s = useFetch(`/analytics/placement${qs({ cohort_id: cohortId, course })}`);
  const table = (rows) => rows.length ? <ul className="plain">{rows.map((r) => <li key={r.student_id}><StudentLink r={r} /> – {val(r.readiness)} <span className="chip">{titleCase(r.band)}</span></li>)}</ul> : <NoData />;
  return (
    <>
      <PageHead title="Placement Readiness" sub="Overall readiness from technical, aptitude, communication and academic results." />
      <FilterBar />
      <Async state={s}>
        {(d) => (
          <>
            <div className="kpis"><Kpi icon="Briefcase" label="Average readiness" value={val(d.avg_readiness.value)} note={`n=${d.avg_readiness.n}`} tone="ok" /></div>
            <div className="charts"><Panel title="Readiness Bands"><ResponsiveContainer width="100%" height={250}><BarChart data={d.bands}>{grid}<XAxis dataKey="band" tickFormatter={titleCase} {...axis} /><YAxis allowDecimals={false} {...axis} /><Tooltip {...tip} /><Bar dataKey="count" fill="#1a82d4" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></Panel></div>
            <div className="grid g-1-1"><Panel title="Most Ready">{table(d.top)}</Panel><Panel title="Needs the Most Support">{table(d.needs_work)}</Panel></div>
            <small>{d.note}</small>
          </>
        )}
      </Async>
    </>
  );
}
