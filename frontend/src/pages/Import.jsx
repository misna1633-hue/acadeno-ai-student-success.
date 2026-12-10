import { useRef, useState } from "react";
import { api } from "../api";
import { ErrorBox, Panel } from "../components/ui";

export default function Import() {
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState("");
  const [result, setResult] = useState(null);
  const [checkedText, setCheckedText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const input = useRef(null);

  const downloadTemplate = async () => {
    try {
      const t = await api.get("/admin/import/template");
      const url = URL.createObjectURL(new Blob([t.csv], { type: "text/csv" }));
      const a = document.createElement("a");
      a.href = url; a.download = t.filename; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { setError(e.message); }
  };

  const onFile = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.size > 6_000_000) { setError("This file is larger than 6 MB. Split it into smaller files."); return; }
    const reader = new FileReader();
    reader.onload = () => { setText(String(reader.result)); setFileName(f.name); setResult(null); setDone(""); setError(""); };
    reader.onerror = () => setError("Could not read the file.");
    reader.readAsText(f);
  };

  const run = async (dry) => {
    setBusy(true); setError(""); setDone("");
    try {
      const r = await api.post("/admin/import", { csv_text: text, dry_run: dry });
      setResult(r);
      if (dry) setCheckedText(text); else setDone(r.message || "Import complete.");
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  const ready = result?.dry_run && checkedText === text && result.created + result.updated > 0;

  return (
    <>
      <header className="page-head">
        <div><h1>Import students</h1><p className="muted">Upload a CSV of student records. Every file is checked first; nothing is saved until you confirm.</p></div>
        <button className="btn" onClick={downloadTemplate}>Download CSV template</button>
      </header>

      <Panel title="1. Choose a file">
        <div className="dropzone">
          <input ref={input} type="file" accept=".csv,text/csv" onChange={onFile} aria-label="CSV file" />
          <p className="muted">{fileName ? <>Selected <strong>{fileName}</strong> ({text.split("\n").filter(Boolean).length - 1} data rows)</> : "Required columns: name, course, cohort, attendance, assessment, assignment, project, LMS and interview metrics, and the 14 skill scores. Student ID and e-mail are optional."}</p>
        </div>
        <ul className="notes">
          <li>Existing <code>student_id</code> values are updated; blank or new IDs create new students with a sign-in account.</li>
          <li>Percent and score columns must be 0-100. Rows with problems are skipped and listed below.</li>
          <li>Use anonymised data only. New student accounts get the demo password, so change it before real use.</li>
        </ul>
        <button className="btn primary" disabled={!text || busy} onClick={() => run(true)}>{busy && !done ? "Checking…" : "Check file"}</button>
      </Panel>

      {error && <ErrorBox error={error} />}
      {done && <div className="state ok" role="status">{done}</div>}

      {result && (
        <Panel title={result.dry_run ? "2. Check results" : "Import results"}>
          <div className="stats">
            <div className="stat"><span>Rows in file</span><strong>{result.total_rows}</strong></div>
            <div className="stat"><span>{result.dry_run ? "Will be created" : "Created"}</span><strong>{result.created}</strong></div>
            <div className="stat"><span>{result.dry_run ? "Will be updated" : "Updated"}</span><strong>{result.updated}</strong></div>
            <div className="stat"><span>Skipped</span><strong style={{ color: result.skipped ? "#b8325a" : undefined }}>{result.skipped}</strong></div>
          </div>
          {result.warnings.map((w) => <div key={w} className="state warn">{w}</div>)}
          {result.errors.length > 0 && (
            <>
              <h4 className="sub">Problems found {result.error_count > result.errors.length && <small>(showing first {result.errors.length} of {result.error_count})</small>}</h4>
              <div className="table-wrap"><table>
                <thead><tr><th>Row</th><th>Column</th><th>Problem</th></tr></thead>
                <tbody>{result.errors.map((e, i) => <tr key={i}><td>{e.row || "File"}</td><td><code>{e.column || "-"}</code></td><td>{e.message}</td></tr>)}</tbody>
              </table></div>
            </>
          )}
          {result.dry_run && (
            <div className="actions">
              <button className="btn primary" disabled={!ready || busy} onClick={() => run(false)}>{busy ? "Importing…" : `Import ${result.created + result.updated} students`}</button>
              {!ready && <small>{result.created + result.updated === 0 ? "No valid rows to import. Fix the problems above and check again." : "File changed. Check it again first."}</small>}
            </div>
          )}
        </Panel>
      )}
    </>
  );
}
