"""Cohort-level analytics for the admin dashboard (pure pandas, unit-testable without a database)."""
from typing import Dict, Optional

import numpy as np
import pandas as pd
from .ml.features import WEEK_COLS

BANDS = ["Early stage", "Developing", "Almost ready", "Placement ready"]


def _group(df: pd.DataFrame, col: str):
    out = []
    for key, g in df.groupby(col):
        out.append({col: key, "students": int(len(g)), "avg_predicted_score": round(float(g.predicted_score.mean()), 1),
                    "avg_readiness": round(float(g.readiness_score.mean()), 1),
                    "high_risk_pct": round(100 * float((g.risk_level == "high").mean()), 1)})
    return out


def overview(df: pd.DataFrame, roles: Dict[str, dict], role: str) -> dict:
    if df.empty:
        return {"empty": True}
    role = role if role in roles else next(iter(roles))
    risk_counts = df.risk_level.value_counts()
    kpis = {
        "students": int(len(df)),
        "avg_attendance": round(float(df.attendance_pct.mean()), 1),
        "avg_predicted_score": round(float(df.predicted_score.mean()), 1),
        "high_risk": int(risk_counts.get("high", 0)), "medium_risk": int(risk_counts.get("medium", 0)),
        "high_risk_pct": round(100 * float(risk_counts.get("high", 0) / len(df)), 1),
        "avg_readiness": round(float(df.readiness_score.mean()), 1),
        "placement_ready": int((df.readiness_band == "Placement ready").sum()),
        "avg_placement_prob": round(100 * float(df.placement_prob.mean()), 1),
    }
    # engagement trajectory by risk group
    weekly = []
    for i, c in enumerate(WEEK_COLS):
        point = {"week": f"W{i + 1}"}
        for lvl in ("low", "medium", "high"):
            sub = df[df.risk_level == lvl]
            point[lvl] = round(float(sub[c].mean()), 1) if len(sub) else None
        weekly.append(point)
    # cohort skill gap vs. a chosen role
    gaps = []
    for key, (req, w) in roles[role]["skills"].items():
        col = df[f"skill_{key}"]
        gaps.append({"skill": key, "label": key.replace("_", " ").title(), "avg_score": round(float(col.mean()), 1),
                     "required": req, "avg_gap": round(float(np.maximum(0, req - col).mean()), 1),
                     "pct_below": round(100 * float((col < req).mean()), 1)})
    gaps.sort(key=lambda g: -g["avg_gap"])
    top = df.sort_values("risk_prob", ascending=False).head(8)
    return {
        "kpis": kpis,
        "risk_distribution": [{"level": l, "count": int(risk_counts.get(l, 0))} for l in ("low", "medium", "high")],
        "by_course": _group(df, "course"), "by_cohort": _group(df, "cohort"),
        "readiness_bands": [{"band": b, "count": int((df.readiness_band == b).sum())} for b in BANDS],
        "segments": [{"segment": k, "count": int(v)} for k, v in df.segment.value_counts().items()],
        "weekly_engagement": weekly, "skill_gaps": gaps, "role": role,
        "top_at_risk": [{"student_id": r.student_id, "name": r["name"], "course": r.course,
                         "risk_prob": float(r.risk_prob), "predicted_score": float(r.predicted_score),
                         "days_since_last_login": int(r.days_since_last_login)} for _, r in top.iterrows()],
    }
