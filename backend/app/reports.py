"""Report definitions (pure): each returns (headers, rows). Unknown values are exported as blank, never 0."""
from typing import Dict, List, Tuple

from . import analytics2 as A
from .ml import lean

REPORTS = {
    "student-performance": "Student performance", "risk": "Risk analysis", "attendance": "Attendance",
    "skill-gap": "Skill gap analysis", "placement-readiness": "Placement readiness", "cohort-summary": "Cohort summary",
    "mentor-workload": "Mentor workload (admin only)",
}
CSV_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def safe(v):
    """Neutralise spreadsheet formula injection in text cells; blanks stay blank."""
    if v is None:
        return ""
    if isinstance(v, str) and v.startswith(CSV_FORMULA):
        return "'" + v
    return v


def build(kind: str, rows: List[Dict], mentors: List[Dict] = None) -> Tuple[List[str], List[list]]:
    if kind == "student-performance":
        return (["Student ID", "Name", "Cohort", "Attendance %", "Average marks", "Engagement", "Readiness", "Risk level", "Data source"],
                [[r["student_id"], r["name"], r["cohort"], r["attendance"], r["marks"], r["engagement"], r["readiness"], r["risk_level"], r["source"]] for r in rows])
    if kind == "risk":
        order = {"high": 0, "medium": 1, "low": 2, "unknown": 3}
        rs = sorted(rows, key=lambda r: (order.get(r["risk_level"], 4), -(r.get("risk_score") or 0)))
        return (["Student ID", "Name", "Cohort", "Risk level", "Main reasons", "Data completeness", "Model version"],
                [[r["student_id"], r["name"], r["cohort"], r["risk_level"], "; ".join(r.get("reasons", [])[:3]), r.get("completeness"), r.get("model_version")] for r in rs])
    if kind == "attendance":
        rs = sorted(rows, key=lambda r: (r["attendance"] is None, r["attendance"] or 0))
        return (["Student ID", "Name", "Cohort", "Attendance %", "Days inactive"], [[r["student_id"], r["name"], r["cohort"], r["attendance"], r["days_inactive"]] for r in rs])
    if kind == "skill-gap":
        return (["Student ID", "Name"] + lean.SKILLS + ["Skills below benchmark"],
                [[r["student_id"], r["name"]] + [r["skills"].get(s) for s in lean.SKILLS]
                 + [sum(1 for s in lean.SKILLS if r["skills"].get(s) is not None and r["skills"][s] < lean.SKILL_BENCHMARK)] for r in rows])
    if kind == "placement-readiness":
        rs = sorted(rows, key=lambda r: (r["readiness"] is None, -(r["readiness"] or 0)))
        return (["Student ID", "Name", "Cohort", "Readiness", "Band"], [[r["student_id"], r["name"], r["cohort"], r["readiness"], r["band"]] for r in rs])
    if kind == "cohort-summary":
        return (["Cohort", "Students", "Avg attendance %", "Avg marks", "Avg readiness", "High risk"],
                [[c["cohort"], c["students"], c["attendance"], c["marks"], c["readiness"], c["high_risk"]] for c in A.by_cohort(rows)])
    if kind == "mentor-workload":
        return (["Mentor", "E-mail", "Active students", "Cohorts", "Bulk import allowed"],
                [[m["name"], m["email"], m["students"], m["cohorts"], "yes" if m["can_import"] else "no"] for m in (mentors or [])])
    raise KeyError(kind)


def to_csv(headers, rows) -> str:
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for r in rows:
        w.writerow([safe(v) for v in r])
    return buf.getvalue()
