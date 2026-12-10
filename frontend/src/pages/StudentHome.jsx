import { useSearchParams, Link, Navigate } from "react-router-dom";
import { Gauge, SkillGapBars } from "../components/charts";
import { useAuth } from "../auth";
import { titleCase } from "../format";
import { ErrorBox, Loading, useFetch } from "../components/ui";
import { Icon } from "../icons";
import { measures, skillItems, status } from "../studentData";
import { useState } from "react";
import { qs } from "../api";
import { usePublicConfig } from "../components/Privacy";
import { InfoTip, JobMatch, Skills } from "./Workspace";
import { KpiCards, ReadinessTip, AssignmentsProjects, CareerReadiness, RecordSections, SectionHead, SkillCards, WeeklyProgress } from "../components/StudentRecord";

// Where students send questions. Set VITE_ADMIN_EMAIL in frontend/.env to your institute's address.
const ADMIN_EMAIL = import.meta.env.VITE_ADMIN_EMAIL || "";   // otherwise the privacy contact from the server settings is used
const clamp = (v) => Math.max(0, Math.min(100, v ?? 0));
const VIEWS = [["overview", "Overview", "LayoutDashboard"], ["skills", "Skills & Roles", "Radar"], ["jobmatch", "Job Match", "Briefcase"]];

function Measure({ label, value, color }) {
  return (
    <div className="measure">
      <div className="m-top"><span>{label}</span><strong>{value == null ? "–" : `${Math.round(value)}%`}</strong></div>
      <div className="m-bar" role="img" aria-label={`${label}: ${value == null ? "not available yet" : `${Math.round(value)} percent`}`}><i style={{ width: `${clamp(value)}%`, background: color }} /></div>
    </div>
  );
}

/** Your Mentor: name and details on the left, their messages and review comments (newest first) on the right. */
function MentorPanel({ sid, course }) {
  const msgs = useFetch(`/students/${sid}/feedback`);
  const reviews = useFetch(`/students/${sid}/assessments`);
  const KIND = { project: "Project review", interview: "Mock interview", resume: "Resume review" };
  const [showAll, setShowAll] = useState(false);
  const names = msgs.data?.mentors ?? [];
  const items = [
    ...(msgs.data?.messages ?? []).map((f) => ({ key: `f${f.id}`, who: f.author, when: f.created_at, title: null, text: f.message })),
    ...(reviews.data ?? []).filter((a) => a.comments).map((a) => ({ key: `a${a.id}`, who: a.assessor, when: a.created_at, title: `${KIND[a.kind] ?? titleCase(a.kind)}${a.title ? `: ${a.title}` : ""}`, text: a.comments, score: a.score })),
  ].sort((a, b) => (a.when < b.when ? 1 : -1));
  const ago = (iso) => {
    const d = new Date(iso); const days = Math.floor((Date.now() - d.getTime()) / 86400000);
    if (Number.isNaN(days)) return iso;
    return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 14 ? `${days} days ago` : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  };
  return (
    <section className="mrow" aria-label="Your mentor">
      <SectionHead title="Your Mentor" hint="Who reviews your work, and what they have said" />
      <div className="mrow-grid">
        <aside className="mcard">
          <span className="mp-label">Mentor{names.length > 1 ? "s" : ""}</span>
          <strong>{names.length ? names.join(", ") : "Not assigned yet"}</strong>
          {course && <small>{course}</small>}
          <p>{names.length ? "Your mentor reviews your work and sends feedback here." : "You will see your mentor's name here once one is assigned."}</p>
        </aside>
        <div className="mfeed">
          <h3><Icon name="MessageSquareText" size={17} /> Mentor Feedback</h3>
          {msgs.loading || reviews.loading ? <Loading /> : items.length === 0
            ? <p className="mp-empty">No messages yet. When your mentor sends feedback, it will appear here with their name.</p>
            : <><ul className="mp-list">{(showAll ? items : items.slice(0, 5)).map((f) => (
                <li key={f.key}>
                  <div className="mp-meta"><strong>{f.who}</strong><small title={f.when.replace("T", " ")}>{ago(f.when)}</small></div>
                  <div className="mp-msg">{f.title && <b>{f.title}{f.score != null ? ` · Score ${Math.round(f.score)}` : ""}</b>}<p>{f.text}</p></div>
                </li>
              ))}</ul>
              {items.length > 5 && <button type="button" className="link-btn mp-more" aria-expanded={showAll} onClick={() => setShowAll((v) => !v)}>{showAll ? "Show fewer" : `Show previous feedback (${items.length - 5})`}</button>}</>}
        </div>
      </div>
    </section>
  );
}

function SkillsView({ p }) {
  const skills = p.not_assessed ? [] : skillItems(p);
  const focus = p.profile_type === "common_schema" ? (p.focus_areas ?? []).map((f) => ({ label: titleCase(f) })) : (p.learning_plan ?? []);
  return (
    <div className="view">
      <div className="two-col">
        <div><h2>Where You Stand</h2><p className="lede small">Each bar is your score for a skill. The line is the target. Skills are listed with the biggest gap first.</p></div>
        <SkillGapBars items={skills} />
      </div>
      {focus.length > 0 && (
        <>
          <h2 className="sub-h">What To Work On Next</h2>
          <div className="focus-grid">{focus.slice(0, 3).map((f) => (
            <article key={f.label}><Icon name="BookOpenCheck" size={22} /><h3>{titleCase(f.label)}</h3>
              {f.topics?.length > 0 && <p>Topics: {f.topics.join(", ")}</p>}{f.project && <p>Project idea: {f.project}</p>}
              {f.from != null && <small>Now {f.from} · Target {f.to}</small>}</article>
          ))}</div>
        </>
      )}
    </div>
  );
}

/** Student dashboard: one screen. Hero + in-page tabs, so nothing needs a separate menu. */
export default function StudentHome() {
  const { user } = useAuth();
  const cfg = usePublicConfig();
  const contact = ADMIN_EMAIL || (cfg?.privacy_contact?.includes("@") ? cfg.privacy_contact : "");
  const sid = user.student_id;
  const [params, setParams] = useSearchParams();
  const view = VIEWS.some(([k]) => k === params.get("view")) ? params.get("view") : "overview";
  const go = (k) => setParams(k === "overview" ? {} : { view: k }, { replace: true });
  const [role, setRole] = useState("");   // target role chosen on the Skills & Roles tab
  const { data: p, error, loading, reload } = useFetch(sid ? `/students/${sid}/profile${qs({ role })}` : null);
  const first = user.name.split(" ")[0];

  if (!sid) return <section className="sec hero"><div className="wrap"><h1>Hello, {first}!</h1><p className="lede">Your account is set up. Your mentor will add your assessments soon, and your progress will appear here.</p></div></section>;
  if (error) return <div className="wrap pad"><ErrorBox error={error} retry={reload} /></div>;
  if (!p) return <div className="wrap pad"><Loading label="Loading your progress…" /></div>;

  const notYet = !!p.not_assessed;
  const m = notYet ? { overall: null, third: ["Projects", null] } : measures(p);
  const st = status(m.overall);
  const lean = p.profile_type === "common_schema";
  const skills = notYet ? [] : skillItems(p);
  const ready = (m.overall ?? 0) >= 70;
  const who = p.student ?? {};
  const ci = p.cohort_info;
  const line = [who.student_id, who.course, who.cohort, ci?.duration_months ? `${ci.duration_months}-month course` : null].filter(Boolean).join(" · ");

  return (
    <div className={`home tone-${st.cls}`}>
      <section className="hero-row wrap">
        <div className="hero-copy">
          <span className={`status-pill ${st.cls}`}><Icon name={st.icon} size={15} /> {st.title}</span>
          <h1>Hello, {first}!</h1>
          <p className="hero-sub">Here's your learning and career overview.</p>
          {line && <p className="idline">{line}</p>}
          {!notYet && (
            <p className={`cheer ${ready ? "good" : ""}`}><Icon name={ready ? "Trophy" : "Flame"} size={20} />
              <span><strong>{ready ? "Great Job!" : "Keep Going!"}</strong> {ready ? `You're placement-ready${m.band ? ` (${titleCase(m.band)})` : ""}. Keep your skills fresh.` : "Every practice session moves your readiness forward."}</span></p>
          )}
          {notYet && <p className="cheer"><Icon name="Sparkles" size={20} /><span>Your account is ready. Your mentor will record your first assessments soon.</span></p>}
        </div>
        {!notYet && <div className="rgauge"><Gauge value={m.overall} label="Overall Readiness" mark={70} caption={m.band ? titleCase(m.band) : undefined} /><p className="rg-how">How is this calculated? <ReadinessTip p={p} align="right" /></p></div>}
      </section>

      <div className="wrap"><div className="vtabs" role="tablist" aria-label="Dashboard sections">
        {VIEWS.map(([k, label, icon]) => (
          <button key={k} role="tab" aria-selected={view === k} className={view === k ? "on" : ""} onClick={() => go(k)}><Icon name={icon} size={16} /> {label}</button>
        ))}
      </div></div>

      <section className="wrap body">
        {view === "overview" && (notYet || lean) && (
          <>
            {notYet ? <div className="sec-card"><SectionHead title="Your Progress" hint="Where you stand right now" /><p className="lede small">Your progress will appear here after your first assessment.</p></div>
              : <>
                <section className="sec-card" aria-label="Your progress">
                  <SectionHead title="Your Progress" hint="Where you stand right now" />
                  <KpiCards items={[
                    { label: "Predicted final score", icon: "Target", text: m.overall != null ? String(Math.round(m.overall)) : null, unit: "/ 100", note: "Estimate from your current record", tip: <ReadinessTip p={p} /> },
                    { label: "Attendance", icon: "CalendarCheck", text: m.attendance != null ? String(Math.round(m.attendance)) : null, unit: "%", note: "Sessions attended" },
                    { label: "Assessments", icon: "ClipboardCheck", text: m.assessments != null ? String(Math.round(m.assessments)) : null, unit: "%", note: "Average score" },
                    { label: m.third[0], icon: "Layers", text: m.third[1] != null ? String(Math.round(m.third[1])) : null, unit: "%", note: m.third[0] === "Projects" ? "Project quality" : "Completed" }]} />
                </section>
                <WeeklyProgress p={p} />
                <AssignmentsProjects s={p.student ?? {}} sid={sid} />
              </>}
            <div className="sec-card">
              <SectionHead title="Skill Gap Analysis" hint="Your score against the target for each skill" action={!notYet && <button className="link-btn" onClick={() => go("skills")}>Skills &amp; Roles</button>} />
              {notYet ? <p className="lede small">Skill scores will appear after your first assessment.</p> : <SkillCards items={skills} />}
            </div>
            {!notYet && m.overall != null && <CareerReadiness p={p} s={p.student ?? {}} score={m.overall} band={m.band ?? status(m.overall).title} role={null} />}
          </>
        )}
        {view === "overview" && !notYet && !lean && (
          <RecordSections p={p} sid={sid} skills={skills} goSkills={() => go("skills")} />
        )}
        {view === "overview" && <div className="sec-card"><MentorPanel sid={sid} course={who.course} /></div>}
        {view === "skills" && (notYet ? <p className="lede">Skill scores will appear after your first assessment.</p> : <div className="view">{lean ? <SkillsView p={p} /> : <Skills p={p} setRole={setRole} />}</div>)}
        {view === "jobmatch" && <div className="view"><JobMatch sid={sid} /></div>}
      </section>
      <footer className="contact-bar wrap">
        <Icon name="Mail" size={18} />
        <span>Have a question? {contact ? <a href={`mailto:${contact}`}>Contact the admin at {contact}</a> : "Ask your mentor or the program office."}</span>
      </footer>
    </div>
  );
}

/** Old links (/me/skills, /me/job-match, /me/details) open the matching dashboard tab. */
export const ToView = ({ view }) => <Navigate to={`/me?view=${view}`} replace />;
