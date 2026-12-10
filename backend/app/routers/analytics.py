"""Dashboard analytics endpoints. Every query is scoped by role: admin = all, mentor = assigned students/cohorts."""
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import analytics2 as A
from ..ai import insights
from ..db import get_db
from ..ml import lean
from ..ml.engine import lean_input
from ..models import AuditLog, Cohort, Prediction, Student, SyncRun, User, WeeklyMetric
from ..rbac import scope_condition, staff_user

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _everyone() -> User:
    """A transient admin-scoped principal, used only to compute institution-wide averages for a mentor's comparison."""
    return User(id=0, email="", password_hash="", full_name="", role="admin")


def build_rows(db: Session, user: User, cohort_id: Optional[int] = None, course: Optional[str] = None) -> List[Dict]:
    conds = [Student.status == "active"]
    sc = scope_condition(db, user)
    if sc is not None:
        conds.append(sc)
    if cohort_id:
        conds.append(Student.cohort_id == cohort_id)
    if course:
        conds.append(Student.course == course)
    rows = []
    now = datetime.utcnow()
    for st, p in db.execute(select(Student, Prediction).join(Prediction, Prediction.student_id == Student.student_id).where(*conds)).all():
        li = lean_input(st)
        sk, risk, eng = lean.skills(li), lean.risk(li), lean.engagement(li)
        if st.last_activity_at:
            idle = (now - st.last_activity_at).days
        elif st.data_source == "SYNTHETIC_TRAINING":
            idle = st.days_since_last_login
        else:
            idle = None
        ready_ok = p.readiness_band != "Insufficient data"
        rows.append({
            "student_id": st.student_id, "name": st.name, "course": st.course, "cohort": st.cohort if st.cohort != "Unassigned" else None, "mentor_id": st.mentor_id,
            "source": st.data_source, "attendance": li["attendance_pct"], "marks": st.average_marks, "engagement": eng["score"],
            "engagement_level": eng["level"], "readiness": p.readiness_score if ready_ok else None, "band": p.readiness_band,
            "skills": sk, "risk_level": p.risk_level, "risk_score": round(p.risk_prob * 100, 1), "model_family": p.model_family,
            "model_version": p.model_version, "completeness": p.data_completeness, "days_inactive": idle,
            "reasons": [f"{f['factor']} {f['value']:.0f}%" for f in risk.get("factors", []) if f["direction"] == "raises risk"]})
    return rows


def _metrics(db: Session, user: User, weeks: int, cohort_id: Optional[int], course: Optional[str] = None):
    since = date.today() - timedelta(weeks=weeks)
    ids = select(Student.student_id).where(Student.status.notin_(("left", "archived")))
    sc = scope_condition(db, user)
    if sc is not None:
        ids = ids.where(sc)
    if cohort_id:
        ids = ids.where(Student.cohort_id == cohort_id)
    if course:
        ids = ids.where(Student.course == course)
    return db.scalars(select(WeeklyMetric).where(WeeklyMetric.student_id.in_(ids), WeeklyMetric.week_start >= since)).all()


def _trend(db: Session, user: User, weeks: int, cohort_id: Optional[int], course: Optional[str] = None) -> List[Dict]:
    ms = _metrics(db, user, weeks, cohort_id, course)
    return A.weekly_trend([{"week_start": m.week_start, "attendance_pct": m.attendance_pct, "logins": m.logins, "activity_count": m.activity_count} for m in ms])


def _recent(db: Session, user: User) -> List[Dict]:
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(8)
    if user.role != "admin":
        q = q.where(AuditLog.actor_id == user.id)
    return [{"at": r.created_at.isoformat(timespec="minutes"), "actor": r.actor_name, "action": r.action.replace("_", " "), "target": f"{r.target_type} {r.target_id}".strip()}
            for r in db.scalars(q).all()]


@router.get("/overview")
def overview(cohort_id: Optional[int] = None, course: Optional[str] = None, weeks: int = 8, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    rows = build_rows(db, user, cohort_id, course)
    trend = _trend(db, user, weeks, cohort_id, course)
    last_sync = db.scalar(select(SyncRun).order_by(SyncRun.id.desc()).limit(1)) if user.role == "admin" else None
    sm = _metrics(db, user, weeks, cohort_id, course)
    status_trend = A.status_trend([{"student_id": m.student_id, "week_start": m.week_start, "activity_count": m.activity_count} for m in sm])
    compare = None
    if user.role == "mentor":   # institution-wide AVERAGES only (no student data) next to this mentor's own students
        compare = A.compare_with_institution(rows, build_rows(db, _everyone(), cohort_id, course))
    ds = A.data_status(rows)
    ds["last_sync"] = {"connector": last_sync.connector, "mode": last_sync.mode, "status": last_sync.status,
                       "at": last_sync.started_at.isoformat(timespec="minutes")} if last_sync else None
    return {"summary": A.summary(rows), "risk_distribution": A.risk_distribution(rows), "readiness_bands": A.readiness_bands(rows),
            "by_cohort": A.by_cohort(rows), "attendance": A.attendance_summary(rows), "trend": trend, "status_trend": status_trend, "compare": compare, "attention": A.attention(rows, 10), "data_status": ds,
            "recent_activity": _recent(db, user), "insights": insights.generate(rows, trend)}


@router.get("/academic")
def academic(cohort_id: Optional[int] = None, course: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    rows = build_rows(db, user, cohort_id, course)
    low = sorted([r for r in rows if r["marks"] is not None and r["marks"] < 50], key=lambda r: r["marks"])[:10]
    return {"marks_distribution": A.histogram(r["marks"] for r in rows), "attendance_distribution": A.histogram(r["attendance"] for r in rows),
            "by_cohort": A.by_cohort(rows), "avg_marks": A.summary(rows)["avg_marks"], "avg_attendance": A.summary(rows)["avg_attendance"],
            "low_performers": [{"student_id": r["student_id"], "name": r["name"], "marks": r["marks"], "attendance": r["attendance"]} for r in low]}


@router.get("/engagement")
def engagement(cohort_id: Optional[int] = None, course: Optional[str] = None, weeks: int = 8, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    rows = build_rows(db, user, cohort_id, course)
    idle = sorted(A.inactive(rows, 14), key=lambda r: -r["days_inactive"])[:15]
    return {"levels": A.engagement_levels(rows), "trend": _trend(db, user, weeks, cohort_id, course), "avg_engagement": A.summary(rows)["avg_engagement"],
            "inactive": [{"student_id": r["student_id"], "name": r["name"], "days_inactive": r["days_inactive"]} for r in idle]}


@router.get("/skills")
def skills(cohort_id: Optional[int] = None, course: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    rows = build_rows(db, user, cohort_id, course)
    return {"skills": A.skill_summary(rows), "benchmark": lean.SKILL_BENCHMARK,
            "note": "Problem Solving is the mean of Programming and Aptitude. Domain Knowledge is average marks. Unknown scores are excluded, not counted as 0."}


@router.get("/placement")
def placement(cohort_id: Optional[int] = None, course: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    rows = build_rows(db, user, cohort_id, course)
    ready = sorted([r for r in rows if r["readiness"] is not None], key=lambda r: -r["readiness"])
    return {"bands": A.readiness_bands(rows), "avg_readiness": A.summary(rows)["avg_readiness"],
            "top": [{"student_id": r["student_id"], "name": r["name"], "readiness": r["readiness"], "band": r["band"]} for r in ready[:10]],
            "needs_work": [{"student_id": r["student_id"], "name": r["name"], "readiness": r["readiness"], "band": r["band"]} for r in ready[-10:][::-1]],
            "note": "Readiness is a transparent score from technical, aptitude, communication and academic results. It is not a placement prediction."}


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=300)


@router.post("/ask")
def ask(body: AskIn, cohort_id: Optional[int] = None, course: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    return {**insights.ask(body.question, build_rows(db, user, cohort_id, course)), "method": "rule-based lookup over your dashboard data (no language model)"}
