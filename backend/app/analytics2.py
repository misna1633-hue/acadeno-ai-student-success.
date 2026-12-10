"""Dashboard analytics over the common student schema (pure Python - unit-tested without a database).

Input: a list of row dicts (see rows_from_db in routers/analytics.py). Averages only use KNOWN values and always report `n`
(how many students contributed), so a missing value can never pull a metric towards zero.
"""
from collections import Counter, defaultdict
from typing import Dict, List, Optional

from .ml import lean

BANDS = ["Early stage", "Developing", "Almost ready", "Placement ready"]


def avg(vals, nd=1):
    v = [x for x in vals if x is not None]
    return {"value": round(sum(v) / len(v), nd), "n": len(v)} if v else {"value": None, "n": 0}


def summary(rows: List[Dict]) -> Dict:
    lv = Counter(r["risk_level"] for r in rows)
    ready = [r for r in rows if r.get("readiness") is not None]
    return {"students": len(rows),
            "avg_attendance": avg(r["attendance"] for r in rows),
            "avg_marks": avg(r["marks"] for r in rows),
            "avg_engagement": avg(r["engagement"] for r in rows),
            "avg_readiness": avg(r["readiness"] for r in rows),
            "high_risk": lv.get("high", 0), "medium_risk": lv.get("medium", 0), "low_risk": lv.get("low", 0),
            "risk_unknown": lv.get("unknown", 0),
            "placement_ready": sum(1 for r in ready if r["band"] == "Placement ready")}


def _pct(n, total):
    return round(100.0 * n / total, 1) if total else 0.0


def risk_distribution(rows):
    c = Counter(r["risk_level"] for r in rows)
    return [{"level": l, "count": c.get(l, 0), "pct": _pct(c.get(l, 0), len(rows))} for l in ("low", "medium", "high", "unknown")]


def readiness_bands(rows):
    """The categories are the ones the readiness model produces; 'Insufficient data' appears only when some students have it."""
    c = Counter(r["band"] for r in rows)
    out = [{"band": b, "count": c.get(b, 0), "pct": _pct(c.get(b, 0), len(rows))} for b in BANDS]
    if c.get("Insufficient data"):
        out.append({"band": "Insufficient data", "count": c["Insufficient data"], "pct": _pct(c["Insufficient data"], len(rows))})
    return out


def by_cohort(rows):
    g = defaultdict(list)
    for r in rows:
        g[r["cohort"] or "Unassigned"].append(r)
    return [{"cohort": k, "students": len(v), "attendance": avg(x["attendance"] for x in v)["value"], "marks": avg(x["marks"] for x in v)["value"],
             "readiness": avg(x["readiness"] for x in v)["value"], "high_risk": sum(1 for x in v if x["risk_level"] == "high")}
            for k, v in sorted(g.items())]


def skill_summary(rows):
    out = []
    for name in lean.SKILLS:
        vals = [r["skills"].get(name) for r in rows]
        known = [v for v in vals if v is not None]
        a = avg(vals)
        out.append({"skill": name, "avg": a["value"], "n": a["n"], "benchmark": lean.SKILL_BENCHMARK,
                    "pct_below": round(100 * sum(1 for v in known if v < lean.SKILL_BENCHMARK) / len(known), 1) if known else None,
                    "gap": round(max(0.0, lean.SKILL_BENCHMARK - a["value"]), 1) if a["value"] is not None else None})
    return out


def histogram(values, edges=(0, 40, 50, 60, 70, 80, 90, 101)):
    known = [v for v in values if v is not None]
    return [{"range": f"{int(a)}-{int(b) - 1 if b > 100 else int(b)}", "count": sum(1 for v in known if a <= v < b)} for a, b in zip(edges, edges[1:])]


ATT_BANDS = (("Critical (Below 60%)", 0, 60), ("Low (60-74%)", 60, 75), ("Good (75-89%)", 75, 90), ("Excellent (90%+)", 90, 101))


def attendance_summary(rows):
    """Attendance bands, the share meeting the 75% rule of thumb, and the per-cohort average. Unknown attendance is excluded, never counted as 0."""
    known = [r["attendance"] for r in rows if r.get("attendance") is not None]
    bands = [{"band": n, "count": sum(1 for v in known if a <= v < b), "pct": _pct(sum(1 for v in known if a <= v < b), len(known))} for n, a, b in ATT_BANDS]
    return {"average": avg(known)["value"], "n": len(known), "unknown": len(rows) - len(known), "target": 75,
            "meeting_target_pct": _pct(sum(1 for v in known if v >= 75), len(known)), "bands": bands,
            "by_cohort": [{"cohort": c["cohort"], "attendance": c["attendance"], "students": c["students"]} for c in by_cohort(rows) if c["attendance"] is not None]}


def engagement_levels(rows):
    c = Counter(r["engagement_level"] for r in rows)
    return [{"level": l, "count": c.get(l, 0)} for l in ("high", "moderate", "low", "unknown")]


def inactive(rows, days=14):
    return [r for r in rows if r.get("days_inactive") is not None and r["days_inactive"] >= days]


def attention(rows, n=10):
    """Students needing a human look: high risk first, then medium, ordered by risk score. Each row says WHY."""
    order = {"high": 0, "medium": 1}
    cand = [r for r in rows if r["risk_level"] in order]
    cand.sort(key=lambda r: (order[r["risk_level"]], -(r.get("risk_score") or 0)))
    return [{"student_id": r["student_id"], "name": r["name"], "cohort": r["cohort"], "risk_level": r["risk_level"],
             "reasons": r.get("reasons", [])[:3], "attendance": r["attendance"], "marks": r["marks"], "source": r["source"]} for r in cand[:n]]


def data_status(rows):
    c = Counter(r["source"] for r in rows)
    comp = [r["completeness"] for r in rows if r.get("completeness") is not None]
    return {"by_source": dict(c), "synthetic_students": c.get("SYNTHETIC_TRAINING", 0),
            "avg_completeness": round(sum(comp) / len(comp), 2) if comp else None}


def status_trend(metrics: List[Dict], on_track_at: float = 0.7, at_risk_below: float = 0.4):
    """Weekly share of students On Track vs At Risk, from weekly LMS activity compared with each student's OWN average.

    metrics: [{student_id, week_start, activity_count}]. A student is On Track in a week when activity >= 70% of their own
    average, At Risk when it is below 40%; in between counts as neither. Students whose average is 0 or unknown are left out.
    This is a transparent activity proxy, not the risk model's output (which has no weekly history).
    """
    per = defaultdict(list)
    for m in metrics:
        if m.get("activity_count") is not None:
            per[m["student_id"]].append(m)
    mean = {sid: sum(x["activity_count"] for x in v) / len(v) for sid, v in per.items()}
    weeks = defaultdict(lambda: [0, 0, 0])
    for sid, v in per.items():
        if mean[sid] <= 0:
            continue
        for m in v:
            ratio = m["activity_count"] / mean[sid]
            w = weeks[m["week_start"]]
            w[2] += 1
            w[0] += ratio >= on_track_at
            w[1] += ratio < at_risk_below
    return [{"week": str(k), "on_track": _pct(w[0], w[2]), "at_risk": _pct(w[1], w[2]), "students": w[2]} for k, w in sorted(weeks.items()) if w[2]]


def compare_with_institution(mine: List[Dict], everyone: List[Dict]) -> List[Dict]:
    """My students' averages next to the institution average for the same measures (unknown values excluded)."""
    def a(rows, key):
        return avg(r.get(key) for r in rows)["value"]
    keys = (("Attendance", "attendance"), ("Average Marks", "marks"), ("Engagement", "engagement"), ("Readiness", "readiness"))
    return [{"measure": label, "mine": a(mine, k), "institution": a(everyone, k)} for label, k in keys]


def weekly_trend(metrics: List[Dict]):
    """metrics: [{week_start, attendance_pct, logins, activity_count}] for the scoped students -> one point per week."""
    g = defaultdict(list)
    for m in metrics:
        g[m["week_start"]].append(m)
    return [{"week": str(k), "attendance": avg(x["attendance_pct"] for x in v)["value"], "logins": avg(x["logins"] for x in v)["value"],
             "activity": avg(x["activity_count"] for x in v)["value"], "students": len(v)} for k, v in sorted(g.items())]
