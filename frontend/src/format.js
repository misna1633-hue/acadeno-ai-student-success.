/** One place for display labels, so "low", "LOW" and "placement ready" all read "Low" / "Placement Ready". */
const SMALL = new Set(["and", "of", "for", "to", "in", "the"]);

export const titleCase = (v) => {
  if (v === null || v === undefined || v === "") return "";
  return String(v).replace(/[_-]+/g, " ").trim().split(/\s+/)
    .map((w, i) => (i > 0 && SMALL.has(w.toLowerCase()) ? w.toLowerCase() : w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())).join(" ");
};

export const sourceLabel = (s) => ({ SYNTHETIC_TRAINING: "Synthetic Demo", CSV_IMPORT: "CSV Import", SIMULATED_LMS: "Simulated LMS", REAL_LMS: "LMS", MANUAL: "Manual Entry" }[s] ?? titleCase(s));

/** Colours for the four readiness categories the backend produces (plus the "not enough data" case). */
export const BAND_COLORS = { "Placement ready": "#1f8a57", "Almost ready": "#1a82d4", Developing: "#e08a1e", "Early stage": "#c0344f", "Insufficient data": "#8a9aa1" };
export const RISK_COLORS = { low: "#1f8a57", medium: "#e08a1e", high: "#c0344f", unknown: "#8a9aa1" };
