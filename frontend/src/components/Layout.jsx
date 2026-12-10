import { useEffect, useRef, useState } from "react";
import AssistantBot from "./AssistantBot";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { titleCase } from "../format";
import { useAuth } from "../auth";
import { Icon } from "../icons";
import { useTheme } from "../theme";
import { useFetch } from "./ui";

// Navigation. An item is [path, icon, label, end?]; a group is { group, icon, children }. Groups open to show their pages.
// The server enforces access regardless of what is shown here.
const ANALYTICS = { group: "Analytics", icon: "ChartNoAxesCombined", children: [
  ["/academic", "BookOpenCheck", "Academic Performance"], ["/engagement", "Activity", "Engagement Monitoring"],
  ["/skills", "Target", "Skill Gap Analysis"], ["/placement", "Briefcase", "Placement Readiness"]] };
const ADMIN_NAV = [
  ["/", "LayoutDashboard", "Overview", true],
  { group: "Students", icon: "GraduationCap", children: [["/students", "Student Details"], ["/manage/students", "Student Management"]] },
  ["/cohorts", "Layers", "Cohort"],
  { group: "Mentors", icon: "UserCheck", children: [["/mentors", "Mentor Details"], ["/mentor-follow-ups", "Follow-Ups"], ["/users", "Access & Invitations"]] },
  ANALYTICS,
  { group: "Data & Integrations", icon: "PlugZap", children: [["/registry", "Enrolment"], ["/data-import", "Data Import"], ["/integration", "LMS Integration"]] },
  ["/settings", "Settings", "Settings"],
];
const MENTOR_NAV = [
  ["/", "LayoutDashboard", "My Dashboard", true], ["/students", "GraduationCap", "My Students"], ANALYTICS,
  ["/follow-ups", "CalendarCheck", "Follow-Ups"],
  ["/settings", "Settings", "Settings"],
];

function NavGroup({ g, collapsed }) {
  const { pathname } = useLocation();
  const inside = g.children.some(([to]) => pathname === to || pathname.startsWith(`${to}/`));
  const [open, setOpen] = useState(inside);
  useEffect(() => { if (inside) setOpen(true); }, [inside]);
  if (collapsed) return <NavLink to={g.children[0][0]} title={g.group} className={inside ? "active" : ""}><Icon name={g.icon} /><span>{g.group}</span></NavLink>;
  return (
    <div className={`grp ${open ? "open" : ""}`}>
      <button type="button" className={`grp-head ${inside ? "active" : ""}`} aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name={g.icon} /><span>{g.group}</span><Icon name="ChevronDown" size={15} className="chev" />
      </button>
      <div className="grp-items">{g.children.map((c) => { const to = c[0], label = c[c.length - 1]; return (
        <NavLink key={to} to={to} end className={({ isActive }) => (isActive ? "active" : "")}><span>{label}</span></NavLink>
      ); })}</div>
    </div>
  );
}

function useOutside(ref, close) {
  useEffect(() => {
    const h = (e) => { if (e.target.closest(".menu, .icon-btn")) return; if (ref.current && !ref.current.contains(e.target)) close(); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [ref, close]);
}

const STUDENT_NAV = [["/me", "House", "My Home", true], ["/me/skills", "BarChart3", "Skill Gap"], ["/me/job-match", "Briefcase", "Job Match"], ["/me/details", "UserCircle2", "My Profile"]];

/** Breadcrumb trail built only from labels that already exist in the navigation. */
function crumbsFor(pathname, items) {
  const flat = [];
  items.forEach((it) => (it.group ? it.children.forEach((c) => flat.push({ to: c[0], label: c[c.length - 1], group: it.group })) : flat.push({ to: it[0], label: it[2], group: null })));
  const hit = flat.filter(({ to }) => pathname === to || (to !== "/" && pathname.startsWith(`${to}/`))).sort((a, b) => b.to.length - a.to.length)[0];
  if (!hit) {
    const seg = pathname.split("/").filter(Boolean)[0];
    return seg ? [{ label: titleCase(seg) }] : [];
  }
  const out = [];
  if (hit.group) out.push({ label: hit.group });
  const deeper = pathname !== hit.to;
  out.push({ label: hit.label, to: deeper ? hit.to : undefined });
  if (deeper) out.push({ label: decodeURIComponent(pathname.slice(hit.to.length + 1).split("/")[0]) });
  return out;
}

const initialsOf = (n) => (n || "?").split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const nav = useNavigate();
  const { pathname } = useLocation();
  const staff = user.role !== "student";
  const [collapsed, setCollapsed] = useState(() => { try { return localStorage.getItem("side") === "1"; } catch { return false; } });
  const [drawer, setDrawer] = useState(false);
  const [menu, setMenu] = useState(null);
  const [q, setQ] = useState("");
  const ref = useRef(null);
  useOutside(ref, () => setMenu(null));
  useEffect(() => { setDrawer(false); setMenu(null); }, [pathname]);
  useEffect(() => {
    if (!drawer) return undefined;
    const h = (e) => e.key === "Escape" && setDrawer(false);
    document.addEventListener("keydown", h);
    return () => document.removeEventListener("keydown", h);
  }, [drawer]);
  const flip = () => setCollapsed((c) => { try { localStorage.setItem("side", c ? "0" : "1"); } catch { /* ignore */ } return !c; });

  const followups = useFetch(staff ? "/mentor-followups" : null);
  const integ = useFetch(user.role === "admin" ? "/integrations/status" : null);
  const mail = useFetch(user.role === "admin" ? "/invitations/summary" : null);
  const notes = useFetch(staff ? "/notifications" : null);
  const unread = notes.data ?? [];
  const overdue = (followups.data?.open ?? []).filter((f) => f.overdue).length;
  const failedMail = mail.data?.email?.failed ?? 0;
  const bell = overdue + failedMail + unread.length;
  const sim = integ.data?.connectors?.find((c) => c.mode === "simulation");
  const items = !staff ? STUDENT_NAV : user.role === "admin" ? ADMIN_NAV : MENTOR_NAV;
  const trail = crumbsFor(pathname, items);
  const roleLabel = user.role === "student" ? user.student_id : titleCase(user.role);

  if (!staff) {
    return (
      <div className="site student-ui">
        <header className="site-nav">
          <Link className="site-brand" to="/me"><span className="mark" aria-hidden="true"><img src="/acadeno-icon.png" alt="" /></span><div><strong>Acadeno AI</strong><small>Student Success &amp; Career Intelligence</small></div></Link>
          <div className="site-actions" ref={ref}>
            <button className="icon-btn" onClick={toggle} aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}><Icon name={theme === "dark" ? "Sun" : "Moon"} /></button>
            <div style={{ position: "relative" }}>
              <button className="icon-btn avatar-btn" aria-label="Profile menu" aria-expanded={menu === "me"} onClick={() => setMenu(menu === "me" ? null : "me")}>{initialsOf(user.name)}</button>
              {menu === "me" && (
                <div className="menu" role="menu">
                  <div className="head"><strong>{user.name}</strong><small>{roleLabel}</small></div>
                  <Link to="/account"><Icon name="KeyRound" size={16} /> Account & password</Link>
                  <Link to="/privacy" target="_blank"><Icon name="ShieldCheck" size={16} /> Privacy notice</Link>
                  <button onClick={logout}><Icon name="LogOut" size={16} /> Sign out</button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main className="site-main">{children}</main>
        <AssistantBot />
      </div>
    );
  }

  return (
    <div className={`ent ${collapsed ? "collapsed" : ""} ${staff ? "" : "student-ui"} ${drawer ? "drawer-open" : ""}`}>
      <div className="scrim" onClick={() => setDrawer(false)} aria-hidden="true" />
      <aside className="ent-side" id="app-sidebar" aria-label="Sidebar">
        <div className="ent-brand"><span className="mark" aria-hidden="true"><img src="/acadeno-icon.png" alt="" /></span><div><strong>Acadeno AI</strong><small>Student Success &amp; Career Intelligence</small></div>
          <button type="button" className="icon-btn drawer-close" aria-label="Close menu" onClick={() => setDrawer(false)}><Icon name="X" size={18} /></button></div>
        <nav className="ent-nav" aria-label="Main">
          {items.map((it) => it.group
            ? <NavGroup key={it.group} g={it} collapsed={collapsed} />
            : <NavLink key={it[0]} to={it[0]} end={it[3]} title={it[2]} className={({ isActive }) => (isActive ? "active" : "")}><Icon name={it[1]} /><span>{it[2]}</span></NavLink>)}
        </nav>
        <div className="ent-foot">
          <div className="who" title={user.name}><span className="avatar" aria-hidden="true">{initialsOf(user.name)}</span><div><strong>{user.name}</strong><small>{roleLabel}</small></div></div>
          <button type="button" className="collapse-btn" onClick={flip} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} title={collapsed ? "Expand sidebar" : "Collapse sidebar"}><Icon name={collapsed ? "PanelLeftOpen" : "PanelLeftClose"} size={17} /> <span>Collapse</span></button>
        </div>
      </aside>
      <div className="ent-main">
        <header className="ent-top">
          <button type="button" className="icon-btn menu-btn" aria-label="Open menu" aria-controls="app-sidebar" aria-expanded={drawer} onClick={() => setDrawer(true)}><Icon name="Menu" /></button>
          <nav className="crumbs" aria-label="Breadcrumb">
            <Link to={staff ? "/" : "/me"}>Acadeno AI</Link>
            {trail.map((c, i) => (
              <span key={`${c.label}-${i}`} className="crumb">
                <Icon name="ChevronRight" size={14} />
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span aria-current={i === trail.length - 1 ? "page" : undefined}>{c.label}</span>}
              </span>
            ))}
          </nav>
          <span className="grow" />
          {staff && (
            <form className="ent-search" role="search" onSubmit={(e) => { e.preventDefault(); nav(`/students?q=${encodeURIComponent(q.trim())}`); }}>
              <Icon name="Search" size={16} className="ico" />
              <input type="search" aria-label="Search students" placeholder="Search students by name or ID…" value={q} onChange={(e) => setQ(e.target.value)} />
            </form>
          )}
          {user.role === "admin" && (
            <span className={`pill ${sim ? "sim" : ""}`} title="Data synchronisation status">
              <Icon name="RefreshCw" size={13} /><span>{sim?.last_sync ? `Sim sync ${sim.last_sync.status}` : "No LMS connected"}</span>
            </span>
          )}
          <div style={{ position: "relative" }} ref={ref}>
            {staff && (
              <button className="icon-btn" aria-label={`Notifications (${bell})`} onClick={() => setMenu(menu === "bell" ? null : "bell")}>
                <Icon name="Bell" />{bell > 0 && <span className="dot">{bell}</span>}
              </button>
            )}
            {menu === "bell" && (
              <div className="menu" role="menu">
                <div className="head"><strong>Notifications</strong></div>
                {unread.map((n) => <Link key={n.id} to={n.link || "/"} onClick={() => { api.post("/notifications/read").then(() => notes.reload()).catch(() => {}); }}>{n.text}</Link>)}
                {!bell && <p className="muted" style={{ padding: "8px 10px" }}>You're all caught up.</p>}
                {overdue > 0 && <Link to={user.role === "admin" ? "/mentor-follow-ups" : "/follow-ups"}>{overdue} overdue follow-up(s)</Link>}
                {failedMail > 0 && <Link to="/users">{failedMail} invitation e-mail(s) failed</Link>}
              </div>
            )}
          </div>
          <button className="icon-btn" onClick={toggle} aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}><Icon name={theme === "dark" ? "Sun" : "Moon"} /></button>
          <div style={{ position: "relative" }}>
            <button className="icon-btn avatar-btn" aria-label="Profile menu" aria-expanded={menu === "me"} onClick={() => setMenu(menu === "me" ? null : "me")}>{initialsOf(user.name)}</button>
            {menu === "me" && (
              <div className="menu" role="menu">
                <div className="head"><strong>{user.name}</strong><small>{roleLabel}</small></div>
                <Link to="/account"><Icon name="KeyRound" size={16} /> Account & password</Link>
                <Link to="/privacy" target="_blank"><Icon name="ShieldCheck" size={16} /> Privacy notice</Link>
                <button onClick={logout}><Icon name="LogOut" size={16} /> Sign out</button>
              </div>
            )}
          </div>
        </header>
        <main className="ent-content">{children}</main>
        {!staff && <AssistantBot />}
      </div>
    </div>
  );
}
