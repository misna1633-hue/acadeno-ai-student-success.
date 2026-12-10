import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { qs } from "../api";
import { COLORS, ErrorBox, Loading, Meter, Panel, RISK_COLOR, RiskBadge, Select, fmt, useFetch } from "../components/ui";

export default function Overview() {
  const [course, setCourse] = useState("");
  const [cohort, setCohort] = useState("");
  const [role, setRole] = useState("Data Scientist");
  const filters = useFetch("/admin/filters");
  const { data, error, loading, reload } = useFetch(`/admin/overview${qs({ course, cohort, role })}`);

  if (error) return <ErrorBox error={error} retry={reload} />;
  const k = data?.kpis;

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Cohort overview</h1>
          <p className="muted">Who is at risk, how ready the cohort is for placement, and where skills fall short.</p>
        </div>
        <div className="filters">
          <Select label="Course" value={course} onChange={setCourse} options={filters.data?.courses ?? []} all="All courses" />
          <Select label="Cohort" value={cohort} onChange={setCohort} options={filters.data?.cohorts ?? []} all="All cohorts" />
        </div>
      </header>

      {loading && !data ? <Loading /> : data?.empty ? <div className="state">No students yet. Add them under Enrolment, or import a CSV under Data Import.</div> : (
        <>
          <section className="ledger" aria-label="Key figures">
            <div><span>Students</span><strong>{k.students}</strong></div>
            <div><span>Avg attendance</span><strong>{fmt(k.avg_attendance)}%</strong></div>
            <div><span>Predicted final score</span><strong>{fmt(k.avg_predicted_score)}</strong></div>
            <div className="alert"><span>High engagement risk</span><strong>{k.high_risk}</strong><small>{k.high_risk_pct}% of cohort · {k.medium_risk} medium</small></div>
            <div><span>Avg readiness</span><strong>{fmt(k.avg_readiness)}</strong><small>{k.placement_ready} placement ready</small></div>
            <div><span>Est. placement rate</span><strong>{fmt(k.avg_placement_prob)}%</strong></div>
          </section>

          <div className="grid g-2-1">
            <Panel title="Engagement by risk group" aside="weekly LMS activity index">
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={data.weekly_engagement}>
                  <CartesianGrid stroke="#e3e9e8" vertical={false} />
                  <XAxis dataKey="week" tickLine={false} /><YAxis domain={[0, 100]} tickLine={false} width={32} />
                  <Tooltip /><Legend />
                  <Line type="monotone" dataKey="low" name="Low risk" stroke={RISK_COLOR.low} strokeWidth={2.5} dot={false} />
                  <Line type="monotone" dataKey="medium" name="Medium risk" stroke={RISK_COLOR.medium} strokeWidth={2.5} dot={false} />
                  <Line type="monotone" dataKey="high" name="High risk" stroke={RISK_COLOR.high} strokeWidth={2.5} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </Panel>
            <Panel title="Risk groups">
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie data={data.risk_distribution} dataKey="count" nameKey="level" innerRadius={55} outerRadius={85} paddingAngle={2}>
                    {data.risk_distribution.map((d) => <Cell key={d.level} fill={RISK_COLOR[d.level]} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <ul className="legend">
                {data.risk_distribution.map((d) => (
                  <li key={d.level}><i style={{ background: RISK_COLOR[d.level] }} />{d.level[0].toUpperCase() + d.level.slice(1)}<b>{d.count}</b></li>
                ))}
              </ul>
            </Panel>
          </div>

          <div className="grid g-1-1">
            <Panel title="Courses compared" aside="predicted score vs. readiness">
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={data.by_course}>
                  <CartesianGrid stroke="#e3e9e8" vertical={false} />
                  <XAxis dataKey="course" tickLine={false} tick={{ fontSize: 11 }} interval={0} /><YAxis domain={[0, 100]} tickLine={false} width={32} />
                  <Tooltip /><Legend />
                  <Bar dataKey="avg_predicted_score" name="Predicted score" fill={COLORS.teal} radius={[3, 3, 0, 0]} />
                  <Bar dataKey="avg_readiness" name="Readiness" fill={COLORS.amber} radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Panel>
            <Panel title="Placement readiness" aside="students per band">
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={data.readiness_bands}>
                  <CartesianGrid stroke="#e3e9e8" vertical={false} />
                  <XAxis dataKey="band" tickLine={false} tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} tickLine={false} width={32} />
                  <Tooltip />
                  <Bar dataKey="count" name="Students" radius={[3, 3, 0, 0]}>
                    {data.readiness_bands.map((b, i) => <Cell key={b.band} fill={[COLORS.madder, COLORS.amber, COLORS.tealSoft, COLORS.teal][i]} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Panel>
          </div>

          <div className="grid g-2-1">
            <Panel title={`Skill gaps for ${data.role}`} aside={
              <Select label="Target role" value={role} onChange={setRole} options={filters.data?.roles ?? [role]} />}>
              <ResponsiveContainer width="100%" height={Math.max(220, data.skill_gaps.length * 44)}>
                <BarChart data={data.skill_gaps} layout="vertical" margin={{ left: 40 }}>
                  <CartesianGrid stroke="#e3e9e8" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} tickLine={false} />
                  <YAxis type="category" dataKey="label" tickLine={false} width={150} tick={{ fontSize: 12 }} />
                  <Tooltip /><Legend />
                  <Bar dataKey="avg_score" name="Cohort average" fill={COLORS.teal} radius={[0, 3, 3, 0]} />
                  <Bar dataKey="required" name="Role expects" fill="#c9d6d8" radius={[0, 3, 3, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Panel>
            <Panel title="Student segments" aside="K-Means clusters">
              <ul className="seg">
                {data.segments.map((s) => (
                  <li key={s.segment}><span>{s.segment}</span><b>{s.count}</b><Meter value={s.count} max={k.students} /></li>
                ))}
              </ul>
            </Panel>
          </div>

          <Panel title="Highest engagement risk right now" aside={<Link to="/students?risk=high" className="link">See all high-risk students</Link>}>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Student</th><th>Course</th><th>Risk</th><th>Predicted score</th><th>Last login</th></tr></thead>
                <tbody>
                  {data.top_at_risk.map((s) => (
                    <tr key={s.student_id}>
                      <td><Link to={`/students/${s.student_id}`} className="link"><strong>{s.name}</strong></Link><small>{s.student_id}</small></td>
                      <td>{s.course}</td>
                      <td><RiskBadge level="high" prob={s.risk_prob} /></td>
                      <td>{fmt(s.predicted_score)}</td>
                      <td>{s.days_since_last_login} days ago</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}
    </>
  );
}
