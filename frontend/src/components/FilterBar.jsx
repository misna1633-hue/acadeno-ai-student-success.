import { Icon } from "../icons";
import { useFilters } from "../filters";
import { useFetch } from "./ui";

const RANGES = [[4, "Last 4 weeks"], [8, "Last 8 weeks"], [12, "Last 12 weeks"], [26, "Last 26 weeks"]];

/** Course + cohort + date range. Shared by the dashboard and every analytics page; they all read the same state. */
export default function FilterBar({ showRange = true }) {
  const { course, cohortId, weeks, set, reset, active } = useFilters();
  const meta = useFetch("/admin/filters");
  const cohorts = useFetch("/cohorts");
  return (
    <div className="filterbar" role="group" aria-label="Dashboard filters">
      <label><span>Course</span>
        <select value={course} onChange={(e) => set({ course: e.target.value })}>
          <option value="">All Courses</option>{(meta.data?.courses ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
        </select></label>
      <label><span>Cohort / Batch</span>
        <select value={cohortId} onChange={(e) => set({ cohortId: e.target.value, cohortName: (cohorts.data ?? []).find((c) => String(c.id) === e.target.value)?.name ?? "" })}>
          <option value="">All Cohorts</option>{(cohorts.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></label>
      {showRange && (
        <label><span>Date Range</span>
          <select value={weeks} onChange={(e) => set({ weeks: Number(e.target.value) })}>{RANGES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
      )}
      <button type="button" className="btn small ghost" onClick={reset} disabled={!active} title="Clear all filters"><Icon name="RotateCcw" size={14} /> Reset</button>
    </div>
  );
}
