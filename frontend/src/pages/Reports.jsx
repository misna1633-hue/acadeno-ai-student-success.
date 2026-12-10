import { useState } from "react";
import { Icon } from "../icons";
import { Async, PageHead, downloadFile } from "../components/ent";
import { Panel, useFetch } from "../components/ui";
import FilterBar from "../components/FilterBar";
import { useFilters } from "../filters";
import { qs } from "../api";

export default function Reports() {
  const { cohortId, course } = useFilters();
  const list = useFetch("/reports");
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const get = async (key, fmt) => {
    setBusy(key + fmt); setErr("");
    try { await downloadFile(`/reports/${key}.${fmt}${qs({ cohort_id: cohortId, course })}`, `${key}.${fmt}`); } catch (e) { setErr(e.message); } finally { setBusy(""); }
  };
  return (
    <>
      <PageHead title="Reports" sub="Exports contain only the students you are allowed to see. Blank cells mean unknown." />
      <FilterBar showRange={false} />
      {err && <div className="state error" role="alert">{err}</div>}
      <Async state={list}>
        {(rows) => (
          <div className="charts">
            {rows.map((r) => (
              <Panel key={r.key} title={r.title}>
                <div className="filters">
                  <button className="btn" disabled={!!busy} onClick={() => get(r.key, "csv")}><Icon name="FileSpreadsheet" size={15} /> {busy === r.key + "csv" ? "Preparing…" : "CSV"}</button>
                  <button className="btn" disabled={!!busy} onClick={() => get(r.key, "pdf")}><Icon name="FileText" size={15} /> {busy === r.key + "pdf" ? "Preparing…" : "PDF"}</button>
                </div>
              </Panel>
            ))}
          </div>
        )}
      </Async>
    </>
  );
}
