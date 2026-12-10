"""DB <-> ML glue: converts ORM rows to plain dicts, computes and caches predictions."""
import logging
import re
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from sqlalchemy import select
from sqlalchemy.orm import Session

from .ml import career
from .ml.catalog import COURSE_TARGET, SKILL_KEYS
from .ml.engine import has_full_record
from .ml.features import BASE_COLS, WEEK_COLS
from .ml.predictor import Predictor
from .models import JobRole, Prediction, Student
from .profile import build_profile

log = logging.getLogger("services")
EXTRA = ["mock_interview_score", "resume_score", "certifications"]


def student_dict(s: Student) -> dict:
    d = {c: getattr(s, c) for c in BASE_COLS + EXTRA}
    for i, c in enumerate(WEEK_COLS):
        d[c] = float(s.weekly_activity[i])
    d.update(student_id=s.student_id, name=s.name, email=s.email, course=s.course, cohort=s.cohort,
             status=s.status, left_at=s.left_at.date().isoformat() if s.left_at else None, left_reason=s.left_reason)
    return d


def skills_dict(s: Student) -> Dict[str, float]:
    out = {k: 0.0 for k in SKILL_KEYS}
    out.update({r.skill: r.score for r in s.skill_rows})
    return out


def roles_dict(db: Session) -> Dict[str, dict]:
    return {r.name: {"description": r.description, "project": r.project,
                     "skills": {k: (v[0], v[1]) for k, v in r.skills.items()}}
            for r in db.scalars(select(JobRole)).all()}


def profile_for(db: Session, predictor: Predictor, student_id: str, target_role: Optional[str] = None,
                with_explanation: bool = True) -> Optional[dict]:
    s = db.get(Student, student_id)
    if not s:
        return None
    return build_profile(student_dict(s), skills_dict(s), roles_dict(db), predictor, target_role, with_explanation)


def refresh_predictions(db: Session, predictor: Predictor, students: Optional[List[Student]] = None) -> int:
    """(Re)compute ML predictions + readiness for all students and cache them in `predictions`."""
    students = students if students is not None else db.scalars(select(Student).where(Student.status == "active")).all()
    students = [s for s in students if s.status == "active" and has_full_record(s)]  # new / left / lean-schema students are not scored by the full model
    if not students:
        return 0
    roles = roles_dict(db)
    rows = [{**student_dict(s), **{f"skill_{k}": v for k, v in skills_dict(s).items()}} for s in students]
    preds = predictor.predict_rows(rows)
    for s, row, p in zip(students, rows, preds):
        ready = career.readiness_score(row, skills_dict(s), roles, COURSE_TARGET.get(s.course))
        rec = db.get(Prediction, s.student_id) or Prediction(student_id=s.student_id)
        rec.predicted_score, rec.risk_prob = p["predicted_score"], p["risk_prob"]
        rec.risk_level, rec.segment = p["risk_level"], p["segment"]
        rec.readiness_score, rec.readiness_band = ready["score"], ready["band"]
        rec.target_role, rec.placement_prob = ready["target_role"], predictor.placement_probability(ready["score"])
        rec.model_version, rec.computed_at = predictor.version, datetime.utcnow()
        rec.model_family = "full"
        rec.data_completeness = round(1 - len(s.unknown_fields or []) / 8, 2)
        db.add(rec)
    db.commit()
    return len(students)


def load_frame(db: Session, scope=None) -> pd.DataFrame:
    """Active, scored students as a DataFrame. `scope` is an optional SQLAlchemy condition (see rbac.scope_condition)."""
    rows = []
    conds = [Student.status == "active"] + ([scope] if scope is not None else [])
    for s, p in db.execute(select(Student, Prediction).join(Prediction, Prediction.student_id == Student.student_id)
                           .where(*conds)).all():
        rows.append({**student_dict(s), **{f"skill_{k}": v for k, v in skills_dict(s).items()},
                     "predicted_score": p.predicted_score, "risk_prob": p.risk_prob, "risk_level": p.risk_level,
                     "segment": p.segment, "readiness_score": p.readiness_score, "readiness_band": p.readiness_band,
                     "placement_prob": p.placement_prob})
    return pd.DataFrame(rows)


def next_student_id(db: Session) -> str:
    nums = [int(m.group(1)) for sid in db.scalars(select(Student.student_id)).all() if (m := re.match(r"^ACD-(\d+)$", sid))]
    return f"ACD-{(max(nums) if nums else 0) + 1:04d}"
