import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { qs } from "../api";
import { titleCase } from "../format";
import { COLORS, ErrorBox, Loading, Meter, Panel, RiskBadge, Select, fmt, useFetch } from "../components/ui";

const SORTS = [
  { value: "risk", label: "Engagement Risk" }, { value: "score", label: "Predicted Score" },
  { value: "readiness", label: "Readiness" }, { value: "attendance", label: "Attendance" }, { value: "name", label: "Name" },
];
const BANDS = ["Early stage", "Developing", "Almost ready", "Placement ready"];

export default function Students() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [page, setPage] = useState(1);
  const f = { course: params.get("course") ?? "", cohort: params.get("cohort") ?? "", risk: params.get("risk") ?? "",
              band: params.get("band") ?? "", sort: params.get("sort") ?? "risk", order: params.get("order") ?? "desc", q: params.get("q") ?? "" };
  const set = (k, v) => { const p = new URLSearchParams(params); v ? p.set(k, v) : p.delete(k); setParams(p, { replace: true }); setPage(1); };

  useEffect(() => { const t = setTimeout(() => q !== f.q && set("q", q), 350); return () => clearTimeout(t); }, [q]); // eslint-disable-line
  const filters = useFetch("/admin/filters");
  const { data, error, loading, reload } = useFetch(`/admin/students${qs({ ...f, page, page_size: 15 })}`);
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <>
      <header className="page-head">
        <div><h1>Students</h1><p className="muted">{data ? `${data.total} students match` : " "}</p></div>
      </header>
      <Panel>
        <div className="filters wrap">
          <label className="field grow"><span>Search</span><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or ID, e.g. ACD-0042" /></label>
          <Select label="Course" value={f.course} onChange={(v) => set("course", v)} options={filters.data?.courses ?? []} all="All" />
          <Select label="Cohort" value={f.cohort} onChange={(v) => set("cohort", v)} options={filters.data?.cohorts ?? []} all="All" />
          <Select label="Risk" value={f.risk} onChange={(v) => set("risk", v)} options={["high", "medium", "low"].map((v) => ({ value: v, label: titleCase(v) }))} all="Any" />
          <Select label="Readiness" value={f.band} onChange={(v) => set("band", v)} options={BANDS.map((v) => ({ value: v, label: titleCase(v) }))} all="Any" />
          <Select label="Sort By" value={f.sort} onChange={(v) => set("sort", v)} options={SORTS} />
          <button className="btn small" onClick={() => set("order", f.order === "desc" ? "asc" : "desc")}>{f.order === "desc" ? "Highest first" : "Lowest first"}</button>
        </div>
        {error ? <ErrorBox error={error} retry={reload} /> : loading && !data ? <Loading /> : (
          <>
            <div className="table-wrap">
              <table className={loading ? "dim" : ""}>
                <thead><tr><th>Student</th><th>Course</th><th>Attendance</th><th>Predicted Score</th><th>Risk</th><th>Readiness</th><th>Segment</th></tr></thead>
                <tbody>
                  {data.items.map((s) => (
                    <tr key={s.student_id}>
                      <td><Link className="link" to={`/students/${s.student_id}`}><strong>{s.name}</strong></Link><small>{s.student_id} · {s.cohort}</small></td>
                      <td>{s.course}</td>
                      <td>{fmt(s.attendance_pct)}%</td>
                      <td>{fmt(s.predicted_score)}</td>
                      <td><RiskBadge level={s.risk_level} prob={s.risk_prob} /></td>
                      <td><div className="cellmeter"><Meter value={s.readiness_score} color={COLORS.teal} /><span>{fmt(s.readiness_score)}</span></div><small>{titleCase(s.readiness_band)}</small></td>
                      <td>{titleCase(s.segment)}</td>
                    </tr>
                  ))}
                  {!data.items.length && <tr><td colSpan="7" className="empty">No students match these filters. Clear a filter to see more.</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="pager">
              <button className="btn small" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span>Page {page} of {pages}</span>
              <button className="btn small" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
