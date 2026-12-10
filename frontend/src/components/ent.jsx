import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "../icons";
import { titleCase } from "../format";
import { ErrorBox } from "./ui";

/** Counts a number up once when it first appears (skipped for people who prefer reduced motion). */
function useCountUp(target, ms = 800) {
  const [v, setV] = useState(typeof target === "number" ? 0 : target);
  useEffect(() => {
    if (typeof target !== "number") { setV(target); return undefined; }
    let reduce = false;
    try { reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch { /* ignore */ }
    if (reduce) { setV(target); return undefined; }
    let raf; const t0 = performance.now();
    const tick = (t) => { const k = Math.min(1, (t - t0) / ms); setV(Math.round(target * (1 - (1 - k) ** 3))); if (k < 1) raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return v;
}

/** Tiny trend line (no axes) drawn from real weekly values. */
export function Spark({ values, label }) {
  const v = (values ?? []).filter((x) => typeof x === "number");
  if (v.length < 2) return null;
  if (new Set(v).size < 2) return null; // a flat line says nothing, so draw nothing
  const lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1;
  const pts = v.map((y, i) => [(i / (v.length - 1)) * 100, hi === lo ? 16 : 28 - ((y - lo) / span) * 24]);
  const line = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  return (
    <svg className="spark" viewBox="0 0 100 32" preserveAspectRatio="none" role="img" aria-label={label}>
      <path d={`${line} L100 32 L0 32 Z`} className="spark-area" /><path d={line} className="spark-line" />
    </svg>
  );
}

/** Change between the first and last value of a series: relative % for counts, percentage points for shares. */
export function changeOf(values, { points = false, goodWhen = "up" } = {}) {
  const v = (values ?? []).filter((x) => typeof x === "number");
  if (v.length < 2 || new Set(v).size < 2) return null;
  const first = v[0], last = v[v.length - 1];
  const diff = points ? last - first : first === 0 ? null : ((last - first) / first) * 100;
  if (diff == null) return null;
  const n = Math.round(diff * 10) / 10;
  const dir = n === 0 ? "flat" : n > 0 ? "up" : "down";
  return { text: `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n)}${points ? " pts" : "%"}`, dir, tone: dir === "flat" ? "flat" : dir === goodWhen ? "good" : "bad" };
}

export function Kpi({ icon, label, value, note, tone = "", accent = "", to, spark, change, sparkLabel }) {
  tone = `${tone} ${accent}`.trim();
  const nav = useNavigate();
  const shown = useCountUp(value);
  const body = (<><div className="ico"><Icon name={icon} size={18} /></div><div><span>{label}</span><strong>{value == null ? "–" : shown}</strong>{change && <em className={`delta ${change.tone}`} title={sparkLabel}><Icon name={change.dir === "up" ? "ArrowUp" : change.dir === "down" ? "ArrowDown" : "Minus"} size={11} />{change.text}</em>}{note && <small>{note}</small>}</div>{spark && <Spark values={spark} label={sparkLabel} />}</>);
  // only clickable cards get a button role and a pointer cursor
  return to
    ? <button type="button" className={`kpi clickable ${tone}`} onClick={() => nav(to)} title="Open the matching student list">{body}</button>
    : <div className={`kpi ${tone}`}>{body}</div>;
}

export function PageHead({ title, sub, children }) {
  return (
    <header className="page-head">
      <div><h1 style={{ fontSize: "1.5rem" }}>{title}</h1>{sub && <p className="muted">{sub}</p>}</div>
      <div className="filters">{children}</div>
    </header>
  );
}

/** One place for loading / error / empty so every page behaves the same. */
export function Async({ state, empty, children }) {
  if (state.error) return <ErrorBox error={state.error} retry={state.reload} />;
  if (state.loading && !state.data) return <div className="kpis">{[0, 1, 2, 3].map((i) => <div key={i} className="skel" />)}</div>;
  if (empty && empty(state.data)) return <Empty />;
  return children(state.data);
}

export function Empty({ title = "Nothing to show yet", text = "Import students or run the simulated LMS sync to see data here." }) {
  return (
    <div className="empty-state"><Icon name="Inbox" size={34} className="ico" /><h3>{title}</h3><p>{text}</p></div>
  );
}

export const NoData = ({ text = "No data for this view." }) => <div className="chart-empty">{text}</div>;

export const LEVEL_CLASS = { high: "st-bad", medium: "st-warn", low: "st-ok", unknown: "" };
export const LevelBadge = ({ level }) => <span className={`badge risk-${level}`}>{titleCase(level)}</span>;

export async function downloadFile(path, filename) {
  const token = localStorage.getItem("token");
  const res = await fetch(`${import.meta.env.VITE_API_URL || ""}/api${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Download failed");
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}
