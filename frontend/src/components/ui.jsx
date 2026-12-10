import { Icon } from "../icons";
import { titleCase } from "../format";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

export const COLORS = { teal: "#1273c4", tealSoft: "#8dbfe8", navy: "#0a3566", amber: "#c98a0b", madder: "#b8325a", green: "#2e8b57", ink: "#14262e", grey: "#8a9aa1" };
export const RISK_COLOR = { low: COLORS.green, medium: COLORS.amber, high: COLORS.madder };

export function useFetch(path, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const load = useCallback(() => {
    if (!path) return;
    setState((s) => ({ ...s, loading: true, error: null }));
    api.get(path)
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((e) => setState({ data: null, error: e.message, loading: false }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  useEffect(load, [load]);
  return { ...state, reload: load };
}

export function Panel({ title, aside, children, className = "", icon }) {
  return (
    <section className={`panel ${className}`}>
      {(title || aside) && (
        <header className="panel-head">
          <h3>{icon && <span className="ph-ico" aria-hidden="true"><Icon name={icon} size={16} /></span>}{title}</h3>
          {aside && <div className="panel-aside">{aside}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export const Loading = ({ label = "Loading…" }) => <div className="state" role="status">{label}</div>;
export const ErrorBox = ({ error, retry }) => (
  <div className="state error" role="alert">
    {error}
    {retry && <button className="btn small" onClick={retry}>Try again</button>}
  </div>
);

export function RiskBadge({ level, prob }) {
  return (
    <span className={`badge risk-${level}`}>
      {titleCase(level)}
      {prob !== undefined && <b> {Math.round(prob * 100)}%</b>}
    </span>
  );
}

export function Meter({ value, max = 100, color = COLORS.teal }) {
  const w = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <span className="meter" aria-hidden="true">
      <span style={{ width: `${w}%`, background: color }} />
    </span>
  );
}

export function Spark({ values, color = COLORS.teal, width = 120, height = 36 }) {
  const min = Math.min(...values), max = Math.max(...values);
  const span = max - min || 1;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * (width - 4) + 2},${height - 3 - ((v - min) / span) * (height - 6)}`);
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Weekly activity trend">
      <polyline points={pts.join(" ")} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={pts[pts.length - 1].split(",")[0]} cy={pts[pts.length - 1].split(",")[1]} r="3" fill={color} />
    </svg>
  );
}

export function Select({ label, value, onChange, options, all }) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {all && <option value="">{all}</option>}
        {options.map((o) => (typeof o === "string" ? <option key={o} value={o}>{o}</option> : <option key={o.value} value={o.value}>{o.label}</option>))}
      </select>
    </label>
  );
}

/** Minimal renderer for assistant text: **bold** and "- " bullet lines. */
export function RichText({ text }) {
  const bold = (s) => s.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : p));
  const lines = text.split("\n");
  const out = [];
  let list = [];
  const flush = () => { if (list.length) { out.push(<ul key={out.length}>{list}</ul>); list = []; } };
  lines.forEach((l, i) => {
    if (l.trim().startsWith("- ")) list.push(<li key={i}>{bold(l.trim().slice(2))}</li>);
    else { flush(); if (l.trim()) out.push(<p key={out.length}>{bold(l)}</p>); }
  });
  flush();
  return <div className="rich">{out}</div>;
}

export const pct = (x) => `${Math.round(x * 100)}%`;
export const fmt = (x, d = 0) => (x === null || x === undefined ? "–" : Number(x).toFixed(d));
