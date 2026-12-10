"""In-app notifications (the bell). Each user sees and clears only their own."""
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Notification, User
from ..security import current_user

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def add(db: Session, user_id: int, text: str, link: str = "", kind: str = "info"):
    """Queue a notice for one user (the caller commits)."""
    db.add(Notification(user_id=user_id, kind=kind, text=text[:300], link=link, ))


def notify_covering_mentors(db: Session, students: list, skip_ids=()):
    """Tell every active mentor whose cohort/course covers a newly added student (same rule as access_rules.allowed)."""
    from ..models import CohortMentor, MentorCourse
    courses, cohorts = {}, {}
    for mid, c in db.execute(select(MentorCourse.mentor_id, MentorCourse.course)).all():
        courses.setdefault(mid, set()).add(c)
    for mid, c in db.execute(select(CohortMentor.mentor_id, CohortMentor.cohort_id)).all():
        cohorts.setdefault(mid, set()).add(c)
    per = {}
    for st in students:
        for mid in set(courses) | set(cohorts):
            if mid in skip_ids:
                continue
            in_course = st.course in courses.get(mid, set())
            in_cohort = st.cohort_id is not None and st.cohort_id in cohorts.get(mid, set())
            ok = (in_course and in_cohort) if (mid in courses and mid in cohorts) else (in_course if mid in courses else in_cohort)
            if ok:
                per.setdefault(mid, []).append(st)
    for mid, sts in per.items():
        m = db.get(User, mid)
        if m is None or m.role != "mentor" or not m.is_active:
            continue
        if len(sts) == 1:
            x = sts[0]
            add(db, mid, f"New student in your cohort: {x.name} ({x.student_id}), {x.course} · {x.cohort}", f"/students/{x.student_id}", "assignment")
        else:
            add(db, mid, f"{len(sts)} new students in your cohort ({sts[0].cohort})", "/students", "assignment")


@router.get("")
def mine(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
                      .order_by(Notification.id.desc()).limit(30)).all()
    return [{"id": n.id, "kind": n.kind, "text": n.text, "link": n.link, "created_at": n.created_at.isoformat()} for n in rows]


@router.post("/read")
def mark_read(db: Session = Depends(get_db), user: User = Depends(current_user)):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))):
        n.read_at = datetime.utcnow()
    db.commit()
    return {"ok": True}
