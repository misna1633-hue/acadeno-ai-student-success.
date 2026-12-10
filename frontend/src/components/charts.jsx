import { useId, useState } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Sector, Tooltip, XAxis, YAxis } from "recharts";
import { NoData } from "./ent";

const axis = { fontSize: 11, fill: "var(--muted)" };
export const HEALTH = { on_track: "#1f8a57", needs_attention: "#e8a21d", at_risk: "#d9453d" };
const shortWeek = (w) => { const d = new Date(w); return Number.isNaN(d.getTime()) ? String(w) : d.toLocaleDateString(undefined, { day: "2-digit", month: "short" }); };

/** Student health: low risk = On Track, medium = Needs Attention, high = At Risk. Students not scored yet are left out of the percentages. */
export function healthParts(items) {
  const n = (l) => items.find((x) => x.level === l)?.count ?? 0;
  const parts = [{ key: "on_track", name: "On Track", count: n("low") }, { key: "needs_attention", name: "Needs Attention", count: n("medium") }, { key: "at_risk", name: "At Risk", count: n("high") }];
  const total = parts.reduce((a, b) => a + b.count, 0);
  return { parts: parts.map((p) => ({ ...p, pct: total ? Math.round((p.count / total) * 1000) / 10 : 0 })), total, unscored: n("unknown") };
}

/** Donut with the On Track percentage in the middle; slices and legend rows are clickable. */
export function HealthDonut({ items, onPick }) {
  const [active, setActive] = useState(null);
  const { parts, total, unscored } = healthParts(items);
  if (!total) return <NoData text="No risk scores for these filters yet." />;
  const shown = active === null ? parts[0] : parts[active];
  const LEVEL = { on_track: "low", needs_attention: "medium", at_risk: "high" };
  return (
    <div className="health">
      <div className="donut">
        <ResponsiveContainer width="100%" height={210}>
          <PieChart>
            <Pie data={parts} dataKey="count" nameKey="name" innerRadius={66} outerRadius={92} paddingAngle={parts.filter((p) => p.count).length > 1 ? 3 : 0} cornerRadius={5} stroke="none"
              startAngle={90} endAngle={-270} animationDuration={700} activeIndex={active ?? undefined}
              activeShape={(p) => <Sector {...p} outerRadius={p.outerRadius + 6} />}
              onMouseEnter={(_, i) => setActive(i)} onMouseLeave={() => setActive(null)} style={{ cursor: "pointer" }} onClick={(e) => e?.key && onPick?.(LEVEL[e.key])}>
              {parts.map((p) => <Cell key={p.key} fill={HEALTH[p.key]} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-center" aria-hidden="true"><strong>{Math.round(shown.pct)}%</strong><span>{shown.name}</span></div>
      </div>
      <ul className="health-legend" aria-label="Student health breakdown">
        {parts.map((p, i) => (
          <li key={p.key} className={active === i ? "on" : ""} onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}>
            <button type="button" onClick={() => onPick?.(LEVEL[p.key])}><i style={{ background: HEALTH[p.key] }} /><span>{p.name}</span><b>{p.count}</b><small>{p.pct}%</small></button>
          </li>
        ))}
      </ul>
      {unscored > 0 && <p className="chart-foot">{unscored} students are not scored yet and are not included.</p>}
    </div>
  );
}

/** On Track vs At Risk, week by week (share of students whose activity that week was in line with, or well below, their own average). */
export function StatusTrend({ data }) {
  if (!data?.length) return <NoData text="No weekly activity recorded for these filters." />;
  const rows = data.map((d) => ({ ...d, label: shortWeek(d.week) }));
  const Tip = ({ active, payload }) => {
    if (!active || !payload?.length) return null;
    const p = payload[0].payload;
    return <div className="chart-tip"><strong>Week of {p.label}</strong>
      <div><i className="dot" style={{ background: HEALTH.on_track }} /> On Track: {p.on_track}%</div>
      <div><i className="dot" style={{ background: HEALTH.at_risk }} /> At Risk: {p.at_risk}%</div><small>{p.students} students</small></div>;
  };
  const gid = useId().replace(/:/g, "");
  const OR = "#ef8a2d";
  return (
    <>
      <ResponsiveContainer width="100%" height={250}>
        <AreaChart data={rows} margin={{ top: 8, right: 10, left: -14, bottom: 0 }}>
          <defs>
            <linearGradient id={`on${gid}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={HEALTH.on_track} stopOpacity={0.34} /><stop offset="100%" stopColor={HEALTH.on_track} stopOpacity={0} /></linearGradient>
            <linearGradient id={`ar${gid}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={OR} stopOpacity={0.3} /><stop offset="100%" stopColor={OR} stopOpacity={0} /></linearGradient>
          </defs>
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={false} minTickGap={12} />
          <YAxis domain={[0, 100]} tick={axis} tickLine={false} axisLine={false} unit="%" />
          <Tooltip content={<Tip />} cursor={{ stroke: "var(--rule)", strokeWidth: 1 }} />
          <Legend verticalAlign="top" align="right" iconType="circle" height={28} wrapperStyle={{ fontSize: 12 }} />
          <Area type="monotone" dataKey="on_track" name="On Track" stroke={HEALTH.on_track} strokeWidth={2.5} fill={`url(#on${gid})`} dot={{ r: 3.5, strokeWidth: 2, fill: "var(--surface)" }} activeDot={{ r: 6 }} animationDuration={800} />
          <Area type="monotone" dataKey="at_risk" name="At Risk" stroke={OR} strokeWidth={2.5} fill={`url(#ar${gid})`} dot={{ r: 3.5, strokeWidth: 2, fill: "var(--surface)" }} activeDot={{ r: 6 }} animationDuration={800} />
        </AreaChart>
      </ResponsiveContainer>
      <p className="chart-foot">Based on weekly LMS activity compared with each student's own average.</p>
    </>
  );
}

const polar = (cx, cy, r, deg) => [cx + r * Math.cos((deg * Math.PI) / 180), cy - r * Math.sin((deg * Math.PI) / 180)];
const arc = (cx, cy, r, from, to) => { const [x1, y1] = polar(cx, cy, r, from), [x2, y2] = polar(cx, cy, r, to); return `M ${x1} ${y1} A ${r} ${r} 0 ${from - to > 180 ? 1 : 0} 1 ${x2} ${y2}`; };
const ZONES = [["#d9453d", 0, 25], ["#ef8a2d", 25, 50], ["#e8c23d", 50, 75], ["#1f8a57", 75, 100]];

/** Half-circle gauge (value 0-100): coloured zones, a gradient progress arc with a knob, tick labels and an optional band breakdown. */
export function Gauge({ value, label, caption, breakdown, mark }) {
  const id = useId().replace(/:/g, "");
  const v = Math.max(0, Math.min(100, value ?? 0));
  const cx = 120, cy = 118, r = 88;
  const at = (p) => 180 - (p / 100) * 180;
  const [kx, ky] = polar(cx, cy, r, at(v));
  const zone = ZONES.find(([, a, b]) => v >= a && v <= b) ?? ZONES[0];
  return (
    <div className="gauge2">
      <svg viewBox="0 0 240 142" role="img" aria-label={`${label}: ${value == null ? "not available" : `${Math.round(v)} percent`}`}>
        <defs>
          <linearGradient id={`g${id}`} x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stopColor="#ef8a2d" /><stop offset="55%" stopColor="#e8c23d" /><stop offset="100%" stopColor="#1f8a57" /></linearGradient>
          <filter id={`s${id}`} x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="1" stdDeviation="2" floodOpacity=".3" /></filter>
        </defs>
        {ZONES.map(([c, a, b]) => <path key={a} d={arc(cx, cy, r + 13, at(a) - 1, at(b) + 1)} stroke={c} strokeOpacity=".35" strokeWidth="4" fill="none" strokeLinecap="round" />)}
        <path d={arc(cx, cy, r, 180, 0)} stroke="var(--hover)" strokeWidth="16" fill="none" strokeLinecap="round" />
        {value != null && <path d={arc(cx, cy, r, 180, 0)} pathLength="100" stroke={`url(#g${id})`} strokeWidth="16" fill="none" strokeLinecap="round" strokeDasharray={`${v} 100`} className="gauge-fill" />}
        {[0, 100].map((t) => { const [tx] = polar(cx, cy, r, at(t));
          return <text key={t} x={tx} y={cy + 20} textAnchor="middle" fontSize="9" fill="var(--muted)">{t}</text>; })}
        {mark != null && (() => { const [x1, y1] = polar(cx, cy, r - 12, at(mark)), [x2, y2] = polar(cx, cy, r + 22, at(mark)), [tx, ty] = polar(cx, cy, r + 32, at(mark));
          return <g aria-hidden="true"><line x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--ink)" strokeWidth="1.6" strokeDasharray="2 2" /><text x={tx} y={ty + 3} textAnchor="middle" fontSize="8.5" fill="var(--muted)">{mark}</text></g>; })()}
        {value != null && <circle cx={kx} cy={ky} r="9" fill="var(--surface)" stroke={zone[0]} strokeWidth="4" filter={`url(#s${id})`} className="gauge-knob" />}
        <text x={cx} y={cy - 14} textAnchor="middle" fontSize="30" fontWeight="700" fill="var(--ink)">{value == null ? "–" : `${Math.round(v)}%`}</text>
        <text x={cx} y={cy + 3} textAnchor="middle" fontSize="10" fill="var(--muted)" letterSpacing=".04em">{label.toUpperCase()}</text>
      </svg>
      {caption && <p className="gauge-caption">{caption}</p>}
      {breakdown?.length > 0 && (
        <ul className="gauge-bands" aria-label="Breakdown by readiness band">
          {breakdown.map((b) => (
            <li key={b.name}><i style={{ background: b.color }} /><span>{b.name}</span><b>{b.count}</b><em><u style={{ width: `${b.pct}%`, background: b.color }} /></em><small>{b.pct}%</small></li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Mentor view: my students next to the institution average on the same measures. */
export function CompareBars({ data }) {
  const rows = (data ?? []).filter((d) => d.mine != null || d.institution != null);
  if (!rows.length) return <NoData text="No comparable data yet." />;
  const Tip = ({ active, payload }) => {
    if (!active || !payload?.length) return null;
    const p = payload[0].payload;
    return <div className="chart-tip"><strong>{p.measure}</strong><div>My Students: {p.mine ?? "–"}</div><div>Institution Average: {p.institution ?? "–"}</div></div>;
  };
  const verdict = (r) => {
    if (r.mine == null || r.institution == null) return `${r.measure}: not enough data yet.`;
    const d = Math.round(r.mine - r.institution);
    if (d === 0) return `${r.measure}: your students are exactly level with the institution average.`;
    return `${r.measure}: your students are ${Math.abs(d)} point${Math.abs(d) === 1 ? "" : "s"} ${d > 0 ? "above" : "below"} the institution average.`;
  };
  const lab = { position: "top", fontSize: 12, fontWeight: 600, fill: "var(--ink)", formatter: (v) => (v == null ? "" : `${Math.round(v)}%`) };
  return (
    <>
    <ResponsiveContainer width="100%" height={250}>
      <BarChart data={rows} margin={{ top: 22, right: 8, left: -14, bottom: 0 }} barGap={4} barCategoryGap="22%">
        <CartesianGrid strokeDasharray="3 3" stroke="var(--rule)" vertical={false} />
        <XAxis dataKey="measure" tick={axis} tickLine={false} />
        <YAxis domain={[0, 100]} tick={axis} tickLine={false} axisLine={false} unit="%" />
        <Tooltip content={<Tip />} cursor={{ fill: "var(--hover)" }} />
        <Legend verticalAlign="top" align="right" iconType="circle" height={28} wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="mine" name="My Students" fill="#1a82d4" radius={[6, 6, 0, 0]} animationDuration={600} label={lab} />
        <Bar dataKey="institution" name="Institution Average" fill="#a9b9cb" radius={[6, 6, 0, 0]} animationDuration={600} label={lab} />
      </BarChart>
    </ResponsiveContainer>
    <ul className="verdicts">{rows.map((r) => <li key={r.measure}>{verdict(r)}</li>)}</ul>
    </>
  );
}

/** Small ring used by the student home page. */
export function Ring({ value, label, color, size = 84 }) {
  const v = value == null ? 0 : Math.max(0, Math.min(100, value));
  const r = 30, c = 2 * Math.PI * r;
  return (
    <div className="ring" role="img" aria-label={`${label}: ${value == null ? "not available yet" : `${Math.round(v)} percent`}`}>
      <svg viewBox="0 0 80 80" width={size} height={size}>
        <circle cx="40" cy="40" r={r} fill="none" stroke="var(--hover)" strokeWidth="8" />
        <circle cx="40" cy="40" r={r} fill="none" stroke={color} strokeWidth="8" strokeLinecap="round" strokeDasharray={`${(v / 100) * c} ${c}`} transform="rotate(-90 40 40)" style={{ transition: "stroke-dasharray .8s ease" }} />
        <text x="40" y="45" textAnchor="middle" fontSize="16" fontWeight="700" fill="var(--ink)">{value == null ? "–" : `${Math.round(v)}%`}</text>
      </svg>
      <span>{label}</span>
    </div>
  );
}

/** Skill gap bars. Each row: skill name, a bar for the score, a line at the target, and plain words about the gap.
 *  items: [{label, score, target, extra?}]; score may be null (unknown, shown as "No data yet", never as 0). */
export function SkillGapBars({ items, target = 70 }) {
  const rows = (items ?? []).filter((i) => i.label);
  if (!rows.length) return <NoData text="No skill scores recorded yet." />;
  const tone = (score, t) => (score == null ? "var(--faint)" : score >= t ? "#1f8a57" : score >= t - 10 ? "#e8a21d" : "#d9453d");
  const words = (score, t) => (score == null ? "No data yet" : score >= t ? "Target met" : `${Math.round((t - score) * 10) / 10} points to go`);
  return (
    <div className="skillgap">
      <ul>
        {rows.map((r) => {
          const t = r.target ?? target;
          return (
            <li key={r.label} className={r.score != null && r.score >= t ? "met" : ""}>
              <div className="sg-head"><strong>{r.label}</strong><span><em>{r.score == null ? "–" : Math.round(r.score)}</em><i style={{ color: tone(r.score, t) }}>{words(r.score, t)}</i></span></div>
              <div className="sg-track" role="img" aria-label={`${r.label}: ${r.score == null ? "no data" : r.score} out of ${t} target`}>
                <i style={{ width: `${Math.min(100, r.score ?? 0)}%`, background: tone(r.score, t) }} />
                <u style={{ left: `${t}%` }} title={`Target ${t}`} />
              </div>
              {r.extra && <small>{r.extra}</small>}
            </li>
          );
        })}
      </ul>
      <p className="chart-foot"><u className="sg-key" /> marks the target score of {target}. Green means the target is met, amber is close, red needs work.</p>
    </div>
  );
}
