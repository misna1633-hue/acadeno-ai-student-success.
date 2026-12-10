"""Transparent scoring for the COMMON student schema (LMS / CSV data with many unknown fields).

Why not the trained models? They need 8 weeks of activity, 14 skill tests and interview scores that a typical LMS export does not
contain. Rather than inventing those inputs, the lean engine uses explicit, documented weights over whichever fields are KNOWN.
Unknown (None) values are skipped and the remaining weights re-normalised; `completeness` says how much evidence was available.
These are decision-support scores, not automated decisions. Every constant below is a policy choice an institute can review.
"""
from typing import Dict, List, Optional

VERSION = "lean-rules-1.0"
SKILL_BENCHMARK = 70.0
LOGIN_TARGET_30D = 20       # logins in 30 days that count as "fully engaged"
ACTIVITY_TARGET_30D = 150   # learning events in 30 days that count as "fully engaged"
MIN_COMPLETENESS = 0.40     # below this we say "insufficient data" instead of guessing
HEALTH_HIGH, HEALTH_MEDIUM = 50.0, 65.0   # health < 50 -> high risk, < 65 -> medium
BANDS = [(75, "Placement ready"), (60, "Almost ready"), (40, "Developing"), (0, "Early stage")]

RISK_WEIGHTS = {"attendance": 0.30, "academic": 0.35, "engagement": 0.20, "assignments": 0.15}
LABELS = {"attendance": "Attendance", "academic": "Academic marks", "engagement": "LMS engagement", "assignments": "Assignment completion"}
SKILLS = ["Programming", "Technical", "Aptitude", "Communication", "Problem Solving", "Domain Knowledge"]


def _mean(vals) -> Optional[float]:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else None


def _clip(x: Optional[float]) -> Optional[float]:
    return None if x is None else max(0.0, min(100.0, float(x)))


def components(s: Dict) -> Dict[str, Optional[float]]:
    """s: dict with common-schema keys (any may be None)."""
    total, done = s.get("assignments_total"), s.get("assignments_completed")
    assign = _clip(100.0 * done / total) if (done is not None and total) else None
    logins = None if s.get("login_count") is None else _clip(100.0 * s["login_count"] / LOGIN_TARGET_30D)
    acts = None if s.get("activity_count") is None else _clip(100.0 * s["activity_count"] / ACTIVITY_TARGET_30D)
    return {"attendance": _clip(s.get("attendance_pct")),
            "academic": _clip(_mean([s.get("average_marks"), s.get("avg_assessment_score_known")])),
            "engagement": _mean([logins, acts]), "assignments": assign}


def risk(s: Dict) -> Dict:
    comp = components(s)
    avail = {k: v for k, v in comp.items() if v is not None}
    wsum = sum(RISK_WEIGHTS[k] for k in avail)
    completeness = round(wsum / sum(RISK_WEIGHTS.values()), 2)
    if completeness < MIN_COMPLETENESS:
        return {"level": "unknown", "health": None, "completeness": completeness, "model_version": VERSION, "factors": [],
                "note": "Not enough data to estimate risk. Missing: " + ", ".join(LABELS[k] for k in RISK_WEIGHTS if k not in avail)}
    health = sum(RISK_WEIGHTS[k] * v for k, v in avail.items()) / wsum
    level = "high" if health < HEALTH_HIGH else "medium" if health < HEALTH_MEDIUM else "low"
    factors = []
    for k, v in avail.items():
        w = RISK_WEIGHTS[k] / wsum
        factors.append({"factor": LABELS[k], "value": round(v, 1), "weight": round(w, 2), "impact": round(w * (100 - v), 1),
                        "direction": "raises risk" if v < HEALTH_MEDIUM else "protective"})
    factors.sort(key=lambda f: -f["impact"])
    return {"level": level, "health": round(health, 1), "risk_score": round(100 - health, 1), "completeness": completeness,
            "model_version": VERSION, "factors": factors,
            "missing": [LABELS[k] for k in RISK_WEIGHTS if k not in avail]}


def skills(s: Dict) -> Dict[str, Optional[float]]:
    """Six categories. Problem Solving = mean(coding, aptitude) (a documented proxy). Domain Knowledge = average marks."""
    coding, apt = _clip(s.get("coding_score")), _clip(s.get("aptitude_score"))
    return {"Programming": coding, "Technical": _clip(s.get("avg_assessment_score_known")), "Aptitude": apt,
            "Communication": _clip(s.get("communication_skill_score")), "Problem Solving": _mean([coding, apt]),
            "Domain Knowledge": _clip(s.get("average_marks"))}


def skill_gaps(s: Dict) -> List[Dict]:
    out = []
    for name, v in skills(s).items():
        out.append({"skill": name, "score": None if v is None else round(v, 1), "benchmark": SKILL_BENCHMARK,
                    "gap": None if v is None else round(max(0.0, SKILL_BENCHMARK - v), 1),
                    "status": "unknown" if v is None else "below benchmark" if v < SKILL_BENCHMARK else "meets benchmark"})
    return out


def readiness(s: Dict) -> Dict:
    sk = skills(s)
    technical = _mean([sk["Programming"], sk["Technical"]])
    parts = {"technical": (technical, 0.40), "aptitude": (sk["Aptitude"], 0.25),
             "communication": (sk["Communication"], 0.20), "academic": (sk["Domain Knowledge"], 0.15)}
    avail = {k: v for k, v in parts.items() if v[0] is not None}
    wsum = sum(w for _, w in avail.values())
    completeness = round(wsum / sum(w for _, w in parts.values()), 2)
    base = {"technical": None if technical is None else round(technical, 1),
            "aptitude": None if sk["Aptitude"] is None else round(sk["Aptitude"], 1),
            "communication": None if sk["Communication"] is None else round(sk["Communication"], 1),
            "completeness": completeness, "model_version": VERSION}
    labels = {"technical": "Technical skills (programming and technical tests)", "aptitude": "Aptitude",
              "communication": "Communication", "academic": "Academic marks"}
    # every part with its fixed weight; `weight` shown is the share actually used (weights are re-balanced over the known parts)
    comps = [{"key": k, "label": labels[k], "score": None if parts[k][0] is None else round(parts[k][0], 1),
              "weight": round(100 * w / wsum) if parts[k][0] is not None and wsum else 0, "fixed_weight": round(100 * w),
              "contribution": round(parts[k][0] * w / wsum, 1) if parts[k][0] is not None and wsum else None}
             for k, (_, w) in parts.items()]
    if completeness < MIN_COMPLETENESS:
        return {**base, "overall": None, "band": "Insufficient data", "components": comps}
    overall = sum(v * w for v, w in avail.values()) / wsum
    band = next(name for cut, name in BANDS if overall >= cut)
    return {**base, "overall": round(overall, 1), "band": band, "components": comps}


def engagement(s: Dict) -> Dict:
    c = components(s)
    e = c["engagement"]
    return {"score": None if e is None else round(e, 1),
            "level": "unknown" if e is None else "low" if e < 35 else "moderate" if e < 65 else "high"}
