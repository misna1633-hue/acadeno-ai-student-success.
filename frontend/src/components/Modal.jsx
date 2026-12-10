import { useEffect, useState } from "react";

/** Accessible modal: Escape and backdrop click close it. */
export function Modal({ title, onClose, children, wide = false }) {
  useEffect(() => {
    const h = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", h);
    return () => document.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <header><h3>{title}</h3><button className="icon-btn" aria-label="Close" onClick={onClose}>✕</button></header>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

/** Confirmation dialog. `typeToConfirm` makes the user type a phrase first (used for irreversible actions). */
export function Confirm({ title, children, confirmLabel, danger, typeToConfirm, needsTick, onConfirm, onClose }) {
  const [typed, setTyped] = useState("");
  const [tick, setTick] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const ok = (!typeToConfirm || typed.trim() === typeToConfirm) && (!needsTick || tick);
  const go = async () => {
    setBusy(true); setErr("");
    try { await onConfirm({ typed: typed.trim(), tick }); } catch (e) { setErr(e.message); setBusy(false); }
  };
  return (
    <Modal title={title} onClose={onClose}>
      <div className="stack">
        {children}
        {typeToConfirm && <label className="field"><span>Type <code>{typeToConfirm}</code> to confirm</span><input autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" /></label>}
        {needsTick && <label className="check"><input type="checkbox" checked={tick} onChange={(e) => setTick(e.target.checked)} />{needsTick}</label>}
        {err && <div className="state error" role="alert">{err}</div>}
        <div className="row-end"><button className="btn" onClick={onClose} disabled={busy}>Cancel</button>
          <button className={`btn ${danger ? "danger" : "primary"}`} disabled={!ok || busy} onClick={go}>{busy ? "Working…" : confirmLabel}</button></div>
      </div>
    </Modal>
  );
}

