"""Assembles the full 360-degree student profile (pure Python: no DB / web dependencies)."""
from typing import Dict, Optional

from .ml import career
from .ml.catalog import COURSE_TARGET
from .ml.features import WEEK_COLS
from .ml.predictor import Predictor, to_frame


def build_profile(student: dict, skills: Dict[str, float], roles: Dict[str, dict], predictor: Predictor,
                  target_role: Optional[str] = None, with_explanation: bool = True) -> dict:
    """student: raw columns (BASE_COLS, WEEK_COLS, mock_interview_score, resume_score, certifications, ...)."""
    row = {**student, **{f"skill_{k}": v for k, v in skills.items()}}
    pred = predictor.predict_rows([row])[0]
    feats = to_frame([row]).iloc[0]
    target_role = target_role or COURSE_TARGET.get(student.get("course"))
    ready = career.readiness_score(student, skills, roles, target_role)
    role_name = ready["target_role"]
    gap = career.skill_gap(skills, roles[role_name])
    return {
        "student": student,
        "skills": skills,
        "features": {k: round(float(feats[k]), 3) for k in ("activity_mean", "activity_trend", "recent_drop", "consistency")},
        "weekly_activity": [student[c] for c in WEEK_COLS],
        "prediction": pred,
        "drivers": predictor.explain(row) if with_explanation else {"risk_drivers": [], "performance_drivers": []},
        "readiness": ready,
        "placement_probability": predictor.placement_probability(ready["score"]),
        "target_role": role_name,
        "role_project": roles[role_name].get("project", ""),
        "skill_gap": gap,
        "learning_plan": career.learning_plan(gap["items"]),
        "role_fits": career.recommend_roles(skills, roles),
    }


STUDENT_HIDDEN_PREDICTION = ("risk_prob", "risk_level", "segment", "risk_threshold")


def redact_for_student(profile: dict) -> dict:
    """Students see their skills, readiness and learning plan - not the internal risk model, segment or its drivers."""
    out = dict(profile)
    out["prediction"] = {k: v for k, v in (profile.get("prediction") or {}).items() if k not in STUDENT_HIDDEN_PREDICTION}
    out["drivers"] = {"risk_drivers": [], "performance_drivers": profile.get("drivers", {}).get("performance_drivers", [])}
    out.pop("placement_probability", None)
    out.pop("features", None)
    return out
