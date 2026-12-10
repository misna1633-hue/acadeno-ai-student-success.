import { useState } from "react";
import { Area, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { project } from "../forecast";
import { Icon } from "../icons";
import { fmt } from "./ui";
import { NoData } from "./ent";
import { InfoTip } from "../pages/Workspace";
import { useFetch } from "./ui";
import { titleCase } from "../format";

const TEAL = "#1a82d4";
const TEAL_LIGHT = "#8cc3ef";
const clamp = (v) => Math.max(0, Math.min(100, v ?? 0));

/** Strong / Good / Needs improvement, used for scores out of 100. */
function band3(v) {
  if (v == null) return null;
  return v >= 75 ? { label: "Strong", cls: "ok" } : v >= 60 ? { label: "Good", cls: "info" } : { label: "Needs improvement", cls: "warn" };
}
const Chip = ({ b }) => (b ? <span className={`chip3 ${b.cls}`}>{b.label}</span> : null);

/** One heading style for every section of the student page. */
export function SectionHead({ title, hint, action }) {
  return (
    <header className="sechead">
      <div><h2>{title}</h2>{hint && <p>{hint}</p>}</div>
      {action}
    </header>
  );
}

/** "Your Progress": compact KPI cards, big number first, a small label above and a note below. */
export function KpiCards({ items }) {
  return (
    <div className="kcards" role="list" aria-label="Your progress">
      {items.map((it) => {
        const known = it.text != null && it.text !== "–";
        return (
          <div className="kcard" role="listitem" key={it.label}>
            <span className="kc-label"><Icon name={it.icon} size={15} /> {it.label}{it.tip}</span>
            <strong>{known ? it.text : "–"}{known && it.unit && <i>{it.unit}</i>}</strong>
            {it.note && <small>{it.note}</small>}
          </div>
        );
      })}
    </div>
  );
}

const SKILL_ICON = [[/react|javascript|\bjs\b|front/i, "Code"], [/sql|database|\bdb\b/i, "Database"], [/cloud|deploy|devops/i, "Cloud"], [/backend|api|server/i, "Server"],
  [/dsa|algorithm|problem|aptitude/i, "Puzzle"], [/git|version/i, "GitBranch"], [/communicat|speak|english/i, "MessagesSquare"], [/python|coding|program/i, "Terminal"],
  [/machine|ml\b|\bai\b|model/i, "Brain"], [/data|analy|statistic|excel|tableau|power ?bi/i, "TrendingUp"]];
const skillIcon = (label) => (SKILL_ICON.find(([re]) => re.test(label)) ?? [null, "Sparkles"])[1];

/** Skill Gap Analysis: a small card per skill: emblem and name, a thin progress line, and just the score (black, red when below target). */
export function SkillCards({ items, reco = true }) {
  const rows = (items ?? []).filter((i) => i.label);
  if (!rows.length) return <NoData text="No skill scores recorded yet." />;
  const gaps = rows.filter((r) => r.score != null && r.score < (r.target ?? 70)).map((r) => ({ ...r, gap: Math.round(((r.target ?? 70) - r.score) * 10) / 10 })).sort((a, b) => b.gap - a.gap);
  const focus = gaps[0];
  return (
    <div className="skc">
      <ul>
        {rows.map((r) => {
          const t = r.target ?? 70, sc = r.score, met = sc != null && sc >= t;
          return (
            <li key={r.label} className={`sk ${met ? "met" : ""}`}>
              <div className="sk-top"><span className="sk-ico"><Icon name={skillIcon(r.label)} size={16} /></span><span className="sk-name">{r.label}</span></div>
              <div className="sk-line" role="img" aria-label={`${r.label}: ${sc == null ? "no score yet" : `score ${Math.round(sc)}`}, target ${t}`}>
                <i style={{ width: `${clamp(sc)}%` }} /><u style={{ left: `${clamp(t)}%` }} title={`Target ${t}`} />
              </div>
              <div className="sk-meta"><strong className={sc != null && !met ? "miss" : ""} title={sc == null ? "No score yet" : met ? `Target of ${t} met` : `Below the target of ${t}`}>{sc == null ? "–" : Math.round(sc)}</strong></div>
            </li>
          );
        })}
      </ul>
      {reco && <p className={`reco ${focus ? "" : "met"}`}><Icon name={focus ? "Target" : "CircleCheck"} size={18} />
        <span>{focus ? <><strong>Focus next: {focus.label}.</strong> It is {focus.gap} points below the target of {focus.target ?? 70}.</>
          : <><strong>All skills are at or above target.</strong> Keep practising to stay ahead.</>}</span></p>}
    </div>
  );
}

const axis = { fontSize: 11, fill: "var(--muted)" };

const shortDate = (iso) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }); };

/** "How is this calculated?" tip for the placement readiness score: every part with its score, weight and contribution. */
export function ReadinessTip({ p, align = "left" }) {
  const comps = (p?.readiness?.components ?? []).filter((c) => c.score != null);
  if (!comps.length) return null;
  const lean = p.profile_type === "common_schema";
  const total = p.readiness.score ?? p.readiness.overall;
  return (
    <InfoTip inline align={align} label="How the placement readiness score is calculated">
      <b>How your placement readiness is calculated</b>
      <ul>{comps.map((c) => <li key={c.key}><span>{c.label}</span><em>{fmt(c.score)}/100 × {c.weight}% = {fmt(c.contribution)}</em></li>)}</ul>
      <small>{lean ? "Only the scores recorded for you are used; their weights are re-balanced to add up to 100%. " : ""}The contributions add up to your score{total != null ? ` of ${fmt(total)}` : ""}. 75 or more is Placement ready, 60 to 75 Almost ready, 40 to 60 Developing.</small>
    </InfoTip>
  );
}

/** Where the course stands against today. The last chart week is taken as the current (or most recent) week, so a course ending
 *  in N calendar weeks ends N weeks after it. Returns null when the cohort has no end date. */
export function courseTimeline(ci, nRecorded = 0, today = new Date()) {
  if (!ci || (!ci.end_date && !ci.duration_months)) return null;
  const DAY = 86400000;
  const start = ci.start_date ? new Date(ci.start_date + "T00:00:00") : null;
  const end = ci.end_date ? new Date(ci.end_date + "T23:59:59") : null;
  // course length in weeks: 3 months = 12 weeks, 6 months = 24 weeks; otherwise from the dates
  const total = ci.duration_months ? ci.duration_months * 4 : start && end ? Math.max(1, Math.ceil((end - start) / (7 * DAY))) : null;
  if (!total) return null;
  const ended = end ? end < today : false;
  // the week the student is in: counted from the start date; with no start date, the last recorded week is taken as the current one
  const elapsed = start ? Math.floor((today - start) / (7 * DAY)) + 1 : nRecorded;
  const current = ended ? total : Math.min(total, Math.max(nRecorded, elapsed, 1));
  const weeksLeft = total - current;
  const nice = end ? end.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : null;
  const when = nice ? ` · ${nice}` : "";
  const label = ended ? `Course ended${nice ? ` on ${nice}` : ""}` : weeksLeft === 0 ? `Course ends this week${when}` : weeksLeft === 1 ? `Course ends next week${when}` : `Course ends in ${weeksLeft} weeks${when}`;
  return { total, current, weeksLeft, ended, soon: !ended && weeksLeft <= 1, label, months: ci.duration_months };
}

/** Hover card for the weekly line: the week's value, or, for a projected week, the projected value and its range. */
function WeekTip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload ?? {};
  const r1 = (v) => Math.round(v * 10) / 10;
  if (row.value == null && row.proj != null) {
    return (
      <div className="atip">
        <strong>{label} · projected</strong>
        <p><span>Projected progress</span><b>{r1(row.proj)}</b></p>
        <p><span>Likely range</span><b>{r1(row.band[0])} – {r1(row.band[1])}</b></p>
      </div>
    );
  }
  if (row.value == null) return null;
  return (
    <div className="atip">
      <strong>{label}</strong>
      <p><span>Weekly progress</span><b>{r1(row.value)}</b></p>
    </div>
  );
}

/**
 * Overview for a full-profile student. Each section has its own kind of picture:
 * Your Progress (KPI cards), Weekly Progress (line chart, one point per week), Assignments & Projects (KPI cards + review list),
 * Skill Gap Analysis (skill cards), Career Readiness (scorecard).
 */
/** Weekly Progress: the student's weekly activity through the course, with a projection to the course end. Real weekly data only. */
export function WeeklyProgress({ p }) {
  const weekly = (p.weekly_activity ?? []).filter((v) => v != null).map((v, i) => ({ week: `Week ${i + 1}`, value: Number(v) }));
  const course = courseTimeline(p.cohort_info, weekly.length);
  // "full": the whole course, week 1 to its last week; 4 / 8: only the latest weeks
  const [view, setView] = useState(course ? "full" : 8);
  const range = view === "full" ? (course?.total ?? 8) : view;
  const first = course ? course.current - weekly.length + 1 : 1;           // course week of the first recorded value
  const wk = (n) => `W${n}`;
  const vals = weekly.map((w) => w.value);
  const horizon = course ? (view === "full" ? course.total - course.current : Math.min(view, course.weeksLeft)) : 8;   // never project past the end of the course
  const fc = horizon >= 1 ? project(vals, horizon) : null;
  const recorded = weekly.map((w, i) => ({ week: wk(first + i), value: w.value }));
  const from = view === "full" && course ? 1 : Math.max(first, first + weekly.length - range);
  const upTo = view === "full" && course ? course.total : first + weekly.length - 1 + (fc ? fc.points.length : 0);
  const byWeek = new Map(recorded.map((r) => [r.week, r]));
  const last = first + weekly.length - 1;
  const rows = [];
  for (let n = from; n <= upTo; n++) {
    const r = byWeek.get(wk(n));
    if (r) rows.push(n === last && fc ? { ...r, proj: r.value } : r);
    else if (fc && n > last) rows.push({ week: wk(n), proj: fc.points[n - last - 1].mid, band: [fc.points[n - last - 1].lo, fc.points[n - last - 1].hi] });
    else rows.push({ week: wk(n) });
  }
  const shown = rows.filter((r) => r.value != null);
  const endWeek = course && rows.length && rows[rows.length - 1].week === wk(course.total) ? wk(course.total) : null;
  return (
    <>
      <section className="sec-card" aria-label="Weekly progress">
        <SectionHead title="Weekly Progress" hint="Each point is one week, with attendance, project submissions and logins taken together" />
        <div className="la-chart">
          {weekly.length ? (
            <>
              {course && <p className={`course-end ${course.ended ? "done" : course.soon ? "soon" : ""}`}><Icon name={course.ended ? "CircleCheck" : "CalendarClock"} size={16} /> {course.months ? `${course.months}-month course · ` : ""}{course.label}</p>}
              <div className="chart-bar"><h4>{view === "full" && course ? `Full course · ${course.total} weeks` : `Last ${view} weeks`}</h4>
                {weekly.length > 4 && <div className="rng" role="group" aria-label="Weeks to show">{[...(course ? [["full", "Full course"]] : []), [4, "4 weeks"], [8, "8 weeks"]].map(([k, l]) => <button key={k} type="button" className={view === k ? "on" : ""} aria-pressed={view === k} onClick={() => setView(k)}>{l}</button>)}</div>}
                {fc && <span className="proj-key"><i aria-hidden="true" /> Projection
                  <InfoTip inline align="right" label="How the projection works">A straight line fitted to your weekly points and extended up to the last week of your course (never past it), with the shaded band showing the likely range if you keep your current pace.</InfoTip></span>}
              </div>
              <ResponsiveContainer width="100%" height={250}>
                <ComposedChart data={rows} margin={{ top: 12, right: 18, left: -14, bottom: 0 }}>
                  <defs><linearGradient id="wprog" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={TEAL} stopOpacity={0.4} /><stop offset="100%" stopColor={TEAL} stopOpacity={0} /></linearGradient></defs>
                  <XAxis dataKey="week" tick={axis} tickLine={false} axisLine={false} padding={{ left: 12, right: 12 }} interval={rows.length > 14 ? 1 : "preserveStartEnd"} />
                  <YAxis domain={[0, (max) => Math.max(100, Math.ceil(max / 10) * 10)]} tick={axis} tickLine={false} axisLine={false} />
                  <Tooltip content={<WeekTip />} cursor={{ stroke: TEAL, strokeOpacity: 0.25 }} />
                  {fc && <Area type="monotone" dataKey="band" stroke="none" fill={TEAL_LIGHT} fillOpacity={0.22} activeDot={false} isAnimationActive={false} />}
                  <Area type="monotone" dataKey="value" stroke={TEAL} strokeWidth={2.5} fill="url(#wprog)" dot={{ r: 4 }} activeDot={{ r: 6 }} />
                  {endWeek && <ReferenceLine x={endWeek} stroke={course.soon ? "var(--warn, #d97706)" : "#64748b"} strokeWidth={2} strokeDasharray="4 3" label={{ value: course.ended ? "Course ended" : "Course ends", position: "insideTopLeft", fill: "currentColor", fontSize: 11 }} />}
                  {fc && <Line type="linear" dataKey="proj" stroke={TEAL_LIGHT} strokeWidth={2.5} strokeDasharray="6 5" dot={false} activeDot={{ r: 5, fill: TEAL_LIGHT }} isAnimationActive={false} />}
                </ComposedChart>
              </ResponsiveContainer>
            </>
          ) : <NoData text="Weekly progress appears once weekly data has been recorded." />}
        </div>
      </section>
    </>
  );
}

const rnd = (v) => (v == null ? null : String(Math.round(v)));

/** "Assignments & Projects" panel (shared by full-record and common-schema students). */
export function AssignmentsProjects({ s, sid }) {
  const reviews = useFetch(`/students/${sid}/assessments`);
  const projects = (reviews.data ?? []).filter((a) => a.kind === "project").slice(0, 4);
  return (
      <section className="sec-card" aria-label="Assignments and projects">
        <SectionHead title="Assignments & Projects" hint="What you have submitted and how your project work was reviewed" />
        <div className="ap-grid">
          <div className="ap-kpis">
            <div className="mini"><small>Submission rate</small><strong>{rnd(s.assignments_submitted_pct) ?? "–"}{s.assignments_submitted_pct != null && <i>%</i>}</strong></div>
            <div className="mini"><small>Project quality</small><strong>{rnd(s.project_quality_score) ?? "–"}{s.project_quality_score != null && <i>/ 100</i>}</strong></div>
            <p className="ap-sec"><span><b>{s.projects_completed ?? "–"}</b> projects completed</span><span><b>{s.late_submissions ?? "–"}</b> late submissions</span></p>
            {s.late_submissions > 0 && <p className="insight"><Icon name="Info" size={16} /> You have {s.late_submissions} late submission{s.late_submissions === 1 ? "" : "s"} to review.</p>}
          </div>
          <div className="ap-list">
            <h4>Recent project reviews</h4>
            {projects.length ? (
              <ul>{projects.map((a) => (
                <li key={a.id}>
                  <span className="ap-ico"><Icon name="FolderCheck" size={17} /></span>
                  <div><strong>{a.title || "Project review"}</strong><small>Reviewed {shortDate(a.created_at)}{a.assessor ? ` by ${a.assessor}` : ""}</small></div>
                  <div className="ap-score"><b>{Math.round(a.score)}</b><Chip b={band3(a.score)} /></div>
                </li>
              ))}</ul>
            ) : <p className="cat-empty">{reviews.loading ? "Loading…" : "Your mentor's project reviews will appear here."}</p>}
          </div>
        </div>
      </section>
  );
}

/** "Career Readiness" scorecard: placement readiness, resume, mock interviews and the next-step hint. */
export function CareerReadiness({ p, s, score, band, role }) {
  const weakest = [["resume", s.resume_score, "Update your resume and ask your mentor for a review."], ["mock interview", s.mock_interview_score, "Practise a mock interview and ask your mentor for feedback."]]
    .filter(([, v]) => v != null).sort((a, b) => a[1] - b[1])[0];
  const allStrong = weakest && weakest[1] >= 75 && score >= 70;
  return (
      <section className="sec-card" aria-label="Career readiness">
        <SectionHead title="Career Readiness" hint="Are you ready for placement, and what to improve next" />
        <div className="cr-grid">
          <div className="cr-main">
            <span className="kc-label"><Icon name="Briefcase" size={15} /> Placement readiness <ReadinessTip p={p} /></span>
            <strong>{fmt(score)}<i>/ 100</i></strong>
            <span className={`chip3 ${score >= 70 ? "ok" : score >= 50 ? "info" : "warn"}`}>{titleCase(band)}</span>
            {role && <div className="cr-role"><small>Target role</small><b>{role}</b></div>}
          </div>
          <div className="cr-card"><span className="kc-label"><Icon name="FileText" size={15} /> Resume evaluation</span><strong>{rnd(s.resume_score) ?? "–"}{s.resume_score != null && <i>/ 100</i>}</strong><Chip b={band3(s.resume_score)} /></div>
          <div className="cr-card"><span className="kc-label"><Icon name="Mic" size={15} /> Mock interviews</span><strong>{rnd(s.mock_interview_score) ?? "–"}{s.mock_interview_score != null && <i>/ 100</i>}</strong><Chip b={band3(s.mock_interview_score)} /></div>
        </div>
        {(weakest || allStrong) && (
          <p className={`reco ${allStrong ? "met" : ""}`}><Icon name="Lightbulb" size={18} />
            <span>{allStrong ? <><strong>Your resume and interview scores are strong.</strong> Keep your skills fresh and start applying.</>
              : <><strong>Your {weakest[0]} score ({Math.round(weakest[1])}) is your biggest improvement opportunity.</strong> {weakest[2]}</>}</span></p>
        )}
      </section>
  );
}

export function RecordSections({ p, sid, goSkills, skills }) {
  const s = p.student, r = p.readiness, pr = p.prediction;
  return (
    <>
      <section className="sec-card" aria-label="Your progress">
        <SectionHead title="Your Progress" hint="Where you stand right now" />
        <KpiCards items={[
          { label: "Predicted final score", icon: "Target", text: fmt(pr.predicted_score), unit: "/ 100", note: "Model estimate from your current record",
            tip: <InfoTip inline label="How the readiness score is built">
              <b>How the Readiness Score Is Built</b>
              <ul>{r.components.map((c) => <li key={c.key}><span>{c.label}</span><em>{fmt(c.score)}/100 · {c.weight}% → +{c.contribution}</em></li>)}</ul>
              <small>Each score is multiplied by its weight; the contributions add up to your readiness score.</small>
            </InfoTip> },
          { label: "Attendance", icon: "CalendarCheck", text: rnd(s.attendance_pct), unit: "%", note: "Sessions attended" },
          { label: "Assessments", icon: "ClipboardCheck", text: rnd(s.avg_assessment_score), unit: "%", note: "Average score" },
          { label: "Projects", icon: "Layers", text: rnd(s.project_quality_score), unit: "%", note: "Project quality" },
        ]} />
      </section>

      <WeeklyProgress p={p} />

      <AssignmentsProjects s={s} sid={sid} />

      <section className="sec-card" aria-label="Skill gap analysis">
        <SectionHead title="Skill Gap Analysis" hint="Your score against the target for each skill" action={<button className="link-btn" onClick={goSkills}>Skills &amp; Roles</button>} />
        <SkillCards items={skills} />
      </section>

      <CareerReadiness p={p} s={s} score={r.score} band={r.band} role={r.target_role} />
    </>
  );
}
