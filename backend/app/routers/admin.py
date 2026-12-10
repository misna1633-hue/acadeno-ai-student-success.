from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import analytics, services
from ..ai import recommender
from ..db import get_db
from ..deps import get_predictor
from ..models import Intervention, JobRole, Prediction, Student, User
from ..rbac import admin_user as admin_only
from ..rbac import ensure_access, scope_condition, staff_user

router = APIRouter(prefix="/api/admin", tags=["admin"])

SORTS = {"risk": Prediction.risk_prob, "score": Prediction.predicted_score, "readiness": Prediction.readiness_score,
         "name": Student.name, "attendance": Student.attendance_pct, "id": Student.student_id}


@router.get("/filters")
def filters(db: Session = Depends(get_db), user: User = Depends(staff_user)):
    sc = scope_condition(db, user)
    act = Student.status == "active" if sc is None else (Student.status == "active") & sc
    return {"courses": sorted(db.scalars(select(Student.course).where(act).distinct()).all()),
            "cohorts": sorted(db.scalars(select(Student.cohort).where(act).distinct()).all()),
            "roles": sorted(db.scalars(select(JobRole.name)).all())}


@router.get("/overview")
def overview(course: Optional[str] = None, cohort: Optional[str] = None, role: str = "Data Scientist",
             db: Session = Depends(get_db), user: User = Depends(staff_user)):
    df = services.load_frame(db, scope_condition(db, user))
    if course and not df.empty:
        df = df[df.course == course]
    if cohort and not df.empty:
        df = df[df.cohort == cohort]
    return analytics.overview(df, services.roles_dict(db), role)


@router.get("/students")
def students(course: Optional[str] = None, cohort: Optional[str] = None, risk: Optional[str] = None,
             segment: Optional[str] = None, band: Optional[str] = None, q: Optional[str] = None,
             sort: str = "risk", order: str = "desc", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
             db: Session = Depends(get_db), user: User = Depends(staff_user)):
    conds = [Student.status == "active"]
    sc = scope_condition(db, user)
    if sc is not None: conds.append(sc)  # new (not yet assessed) and left students are not part of the analytics
    if course: conds.append(Student.course == course)
    if cohort: conds.append(Student.cohort == cohort)
    if risk: conds.append(Prediction.risk_level == risk)
    if segment: conds.append(Prediction.segment == segment)
    if band: conds.append(Prediction.readiness_band == band)
    if q: conds.append(or_(Student.name.ilike(f"%{q}%"), Student.student_id.ilike(f"%{q}%")))
    join = Student.student_id == Prediction.student_id
    total = db.scalar(select(func.count()).select_from(Student).join(Prediction, join).where(*conds))
    col = SORTS.get(sort, Prediction.risk_prob)
    stmt = (select(Student).join(Prediction, join).where(*conds)
            .order_by(col.desc() if order == "desc" else col.asc()).offset((page - 1) * page_size).limit(page_size))
    items = []
    for s in db.scalars(stmt).all():
        p = s.prediction
        items.append({"student_id": s.student_id, "name": s.name, "course": s.course, "cohort": s.cohort,
                      "attendance_pct": s.attendance_pct, "avg_assessment_score": s.avg_assessment_score,
                      "days_since_last_login": s.days_since_last_login, "predicted_score": p.predicted_score,
                      "risk_prob": p.risk_prob, "risk_level": p.risk_level, "segment": p.segment,
                      "readiness_score": p.readiness_score, "readiness_band": p.readiness_band, "target_role": p.target_role})
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/model-insights")
def model_insights(predictor=Depends(get_predictor), _: User = Depends(staff_user)):
    m = predictor.metrics
    return {**m, "model_version": predictor.version, "risk_thresholds": {"medium": predictor.medium_from, "high": 0.60}}


# ---------------------------------------------------------------- interventions (Action step)
class InterventionIn(BaseModel):
    student_id: str
    category: str = "Mentoring"
    action: str
    priority: str = "medium"
    note: str = ""


class InterventionPatch(BaseModel):
    status: Optional[str] = None
    note: Optional[str] = None


def _iv(i: Intervention, name: str) -> dict:
    return {"id": i.id, "student_id": i.student_id, "student_name": name, "category": i.category, "action": i.action,
            "priority": i.priority, "status": i.status, "note": i.note, "created_by": i.created_by,
            "created_at": i.created_at.isoformat(timespec="minutes"), "updated_at": i.updated_at.isoformat(timespec="minutes")}


@router.get("/interventions")
def list_interventions(status: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    stmt = select(Intervention, Student.name).join(Student, Student.student_id == Intervention.student_id)
    sc = scope_condition(db, user)
    if sc is not None:
        stmt = stmt.where(sc)
    if status:
        stmt = stmt.where(Intervention.status == status)
    rows = db.execute(stmt.order_by(Intervention.created_at.desc()).limit(300)).all()
    return [_iv(i, n) for i, n in rows]


@router.post("/interventions")
def create_intervention(body: InterventionIn, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    s = ensure_access(db, user, body.student_id)
    iv = Intervention(student_id=s.student_id, category=body.category, action=body.action, priority=body.priority,
                      note=body.note, created_by=user.full_name)
    db.add(iv); db.commit()
    return _iv(iv, s.name)


@router.patch("/interventions/{iid}")
def update_intervention(iid: int, body: InterventionPatch, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    iv = db.get(Intervention, iid)
    if not iv:
        raise HTTPException(404, "Intervention not found")
    ensure_access(db, user, iv.student_id)
    if body.status:
        if body.status not in ("open", "in_progress", "done"):
            raise HTTPException(422, "status must be open, in_progress or done")
        iv.status = body.status
    if body.note is not None:
        iv.note = body.note
    iv.updated_at = datetime.utcnow()
    db.commit()
    return _iv(iv, db.get(Student, iv.student_id).name)


@router.post("/interventions/auto")
def auto_interventions(limit: int = 25, db: Session = Depends(get_db), user: User = Depends(staff_user),
                       predictor=Depends(get_predictor)):
    """Creates one AI-suggested intervention for each high-risk student that has no open action yet."""
    busy = set(db.scalars(select(Intervention.student_id).where(Intervention.status != "done")).all())
    stmt = (select(Student).join(Prediction, Student.student_id == Prediction.student_id)
            .where(Prediction.risk_level == "high", Student.status == "active").order_by(Prediction.risk_prob.desc()))
    sc = scope_condition(db, user)
    if sc is not None:
        stmt = stmt.where(sc)
    created = []
    for s in db.scalars(stmt).all():
        if s.student_id in busy:
            continue
        prof = services.profile_for(db, predictor, s.student_id, with_explanation=False)
        top = recommender.rule_based(prof)[0]
        iv = Intervention(student_id=s.student_id, category=top["category"], priority="high",
                          action=f"{top['title']}: {top['action']}", note=top["reason"], created_by="AI engine")
        db.add(iv); created.append(s.student_id)
        if len(created) >= limit:
            break
    db.commit()
    return {"created": len(created), "student_ids": created}
