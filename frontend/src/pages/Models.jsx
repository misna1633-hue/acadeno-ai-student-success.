import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { COLORS, ErrorBox, Loading, Panel, useFetch } from "../components/ui";

const Stat = ({ label, value, hint }) => (
  <div className="stat"><span>{label}</span><strong>{value}</strong>{hint && <small>{hint}</small>}</div>
);

function Candidates({ rows, cols, selected }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Model</th>{cols.map(([, l]) => <th key={l}>{l}</th>)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.model} className={r.model === selected ? "picked" : ""}>
              <td><strong>{r.model}</strong>{r.model === selected && <small>selected</small>}</td>
              {cols.map(([k]) => <td key={k}>{r[k]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const Importance = ({ data, color }) => (
  <ResponsiveContainer width="100%" height={280}>
    <BarChart data={[...data].slice(0, 8)} layout="vertical" margin={{ left: 40 }}>
      <CartesianGrid stroke="#e3e9e8" horizontal={false} />
      <XAxis type="number" tickLine={false} /><YAxis type="category" dataKey="label" width={170} tickLine={false} tick={{ fontSize: 12 }} />
      <Tooltip /><Bar dataKey="importance" fill={color} radius={[0, 3, 3, 0]} />
    </BarChart>
  </ResponsiveContainer>
);

export default function Models() {
  const { data: m, error, loading, reload } = useFetch("/admin/model-insights");
  if (error) return <ErrorBox error={error} retry={reload} />;
  if (loading || !m) return <Loading />;
  const p = m.performance, r = m.risk, c = r.confusion;
  return (
    <>
      <header className="page-head">
        <div><h1>Model insights</h1><p className="muted">Version {m.model_version} · trained on {m.n_students} synthetic students · {m.n_features} features · scikit-learn {m.sklearn}</p></div>
      </header>

      <div className="grid g-1-1">
        <Panel title="Performance model" aside={p.selected}>
          <p className="muted">{p.task}. Chosen by 5-fold cross-validation; scores below are on a held-out 20% test set.</p>
          <div className="stats">
            <Stat label="R²" value={p.holdout.r2} hint="1.0 is perfect" />
            <Stat label="MAE" value={p.holdout.mae} hint="points of error" />
            <Stat label="RMSE" value={p.holdout.rmse} hint={`baseline ${p.baseline_rmse}`} />
          </div>
        </Panel>
        <Panel title="Engagement-risk model" aside={r.selected}>
          <p className="muted">{r.task}. Decision threshold {r.threshold} was tuned for recall, because missing a struggling student costs more than a false alarm.</p>
          <div className="stats">
            <Stat label="ROC-AUC" value={r.holdout.roc_auc} />
            <Stat label="Recall" value={r.holdout.recall} hint="at-risk students caught" />
            <Stat label="Precision" value={r.holdout.precision} />
            <Stat label="F1" value={r.holdout.f1} />
          </div>
        </Panel>
      </div>

      <div className="grid g-1-1">
        <Panel title="Performance candidates" aside="cross-validation, lower RMSE wins">
          <Candidates rows={p.candidates} selected={p.selected} cols={[["cv_rmse", "RMSE"], ["cv_mae", "MAE"], ["cv_r2", "R²"]]} />
        </Panel>
        <Panel title="Risk candidates" aside="cross-validation, higher ROC-AUC wins">
          <Candidates rows={r.candidates} selected={r.selected} cols={[["cv_roc_auc", "ROC-AUC"], ["cv_pr_auc", "PR-AUC"], ["cv_f1", "F1"], ["cv_recall", "Recall"]]} />
        </Panel>
      </div>

      <div className="grid g-1-1">
        <Panel title="What drives the risk model" aside="permutation importance"><Importance data={r.importance} color={COLORS.madder} /></Panel>
        <Panel title="What drives predicted score" aside="permutation importance"><Importance data={p.importance} color={COLORS.teal} /></Panel>
      </div>

      <div className="grid g-1-1">
        <Panel title="ROC curve (held-out set)">
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={r.roc}>
              <CartesianGrid stroke="#e3e9e8" />
              <XAxis dataKey="fpr" type="number" domain={[0, 1]} tickLine={false} /><YAxis type="number" domain={[0, 1]} tickLine={false} width={32} />
              <Tooltip /><Line dataKey="tpr" stroke={COLORS.madder} strokeWidth={2.5} dot={false} name="True positive rate" />
            </LineChart>
          </ResponsiveContainer>
        </Panel>
        <Panel title="Confusion matrix" aside={`threshold ${r.threshold}`}>
          <div className="confusion">
            <div /><b>Predicted ok</b><b>Predicted at risk</b>
            <b>Actually ok</b><div className="cm good">{c.tn}</div><div className="cm bad">{c.fp}</div>
            <b>Actually at risk</b><div className="cm bad">{c.fn}</div><div className="cm good">{c.tp}</div>
          </div>
          <p className="muted">{c.tp} of {c.tp + c.fn} truly at-risk students were caught; {c.fp} students were flagged unnecessarily.</p>
        </Panel>
      </div>

      <div className="grid g-1-1">
        <Panel title="Readiness score check" aside="transparent formula, validated on past outcomes">
          <div className="stats"><Stat label="ROC-AUC vs. placement" value={m.placement.roc_auc} /></div>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={Object.entries(m.placement.placed_rate_by_band).map(([band, v]) => ({ band, placed: Math.round(v * 100) }))}>
              <CartesianGrid stroke="#e3e9e8" vertical={false} /><XAxis dataKey="band" tickLine={false} /><YAxis unit="%" tickLine={false} width={40} />
              <Tooltip /><Bar dataKey="placed" name="Placed %" fill={COLORS.amber} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Panel>
        <Panel title="Student segments" aside="K-Means, k = 4">
          <div className="table-wrap"><table>
            <thead><tr><th>Segment</th><th>Students</th><th>Avg final score</th><th>At-risk rate</th></tr></thead>
            <tbody>{m.segments.map((s) => <tr key={s.segment}><td><strong>{s.segment}</strong></td><td>{s.size}</td><td>{s.avg_final_score}</td><td>{Math.round(s.at_risk_rate * 100)}%</td></tr>)}</tbody>
          </table></div>
        </Panel>
      </div>
    </>
  );
}
