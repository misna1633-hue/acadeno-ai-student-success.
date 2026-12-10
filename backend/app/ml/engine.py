"""Selects the scoring path per student and stores the result with its model version.

full  : trained scikit-learn models (needs the rich legacy record: weekly activity, 14 skill tests, interview scores)
lean  : transparent common-schema scoring (ml/lean.py) for students whose data came from CSV / LMS
Scoring is only run on demand or after an import. Importing a CSV NEVER retrains a model.
"""
from datetime import datetime
from typing import Dict, List


from . import lean
from .catalog import COURSE_TARGET


def lean_input(st) -> Dict:
    """Common-schema view of a Student. A legacy NOT NULL column listed in unknown_fields counts as unknown, not zero."""
    unknown = set(st.unknown_fields or [])
    return {
        "attendance_pct": None if "attendance_pct" in unknown else st.attendance_pct,
        "average_marks": st.average_marks,
        "avg_assessment_score_known": None if "avg_assessment_score" in unknown else st.avg_assessment_score,
        "assignments_completed": st.assignments_completed, "assignments_total": st.assignments_total,
        "login_count": st.login_count, "activity_count": st.activity_count,
        "aptitude_score": st.aptitude_score, "coding_score": st.coding_score,
        "communication_skill_score": st.communication_skill_score,
    }


def has_full_record(st) -> bool:
    """True when the student has the rich legacy record (weekly activity from the synthetic generator or the 48-column import)."""
    return any(float(x) != 0.0 for x in (st.weekly_activity or []))


def uses_lean(st) -> bool:
    """Students with the full record use the trained models; everyone else (CSV common schema, LMS) uses the transparent lean engine."""
    return not has_full_record(st)


def score_after_import(db, students: List) -> int:
    from ..models import Prediction  # local import

    n = 0
    for st in students:
        if st.status != "active" or not uses_lean(st):
            continue
        s = lean_input(st)
        r, rd = lean.risk(s), lean.readiness(s)
        rec = db.get(Prediction, st.student_id) or Prediction(student_id=st.student_id)
        health = r["health"]
        rec.predicted_score = round(health, 1) if health is not None else 0.0
        rec.risk_prob = round((r["risk_score"] or 0) / 100, 3) if health is not None else 0.0
        rec.risk_level = r["level"]
        rec.segment = "Insufficient data" if r["level"] == "unknown" else f"{lean.engagement(s)['level'].title()} engagement"
        rec.readiness_score = rd["overall"] if rd["overall"] is not None else 0.0
        rec.readiness_band = rd["band"]
        rec.target_role = COURSE_TARGET.get(st.course, "Not set")
        rec.placement_prob = round((rd["overall"] or 0) / 100, 3)  # NOT calibrated: shown as readiness only, never as a probability
        rec.model_version, rec.model_family = lean.VERSION, "lean"
        rec.data_completeness = min(r["completeness"], rd["completeness"])
        rec.computed_at = datetime.utcnow()
        db.add(rec)
        n += 1
    db.commit()
    return n
