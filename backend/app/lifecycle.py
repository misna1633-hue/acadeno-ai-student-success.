"""Student lifecycle rules: Pending Activation / Active / Inactive / Archived.

Storage: `students.status` is new | active | left | archived.
  archived -> Archived        (soft delete: sign-in disabled, nothing removed, hidden from analytics and mentors)
  left     -> Inactive        (quit or suspended; reactivatable)
  otherwise the student's account decides: not yet activated -> Pending Activation, else Active.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from .access_rules import LABELS, LIFECYCLES, PENDING_ACCOUNT, lifecycle_of  # noqa: F401  (pure rules live in access_rules)
from .models import (CohortMentor, Cohort, MentorCourse, Notification, AssessmentResult, ChatMessage, EmailOutbox, Intervention, Invitation, JobMatchLog, MentorAssessment, MentorAssignment,
                     MentorNote, Prediction, StudentFeedback, RecommendationLog, Student, StudentSkill, User, UserActivity, WeeklyMetric, MentorFollowUp)



def lifecycle_condition(name: str):
    """SQL condition on Student (+ an outer-joined User) for a lifecycle name."""
    live = Student.status.notin_(("archived", "left"))
    pend = User.account_status.in_(PENDING_ACCOUNT)
    if name == "archived":
        return Student.status == "archived"
    if name == "inactive":
        return Student.status == "left"
    if name == "pending":
        return and_(live, pend)
    if name == "active":
        return and_(live, or_(User.account_status.is_(None), User.account_status.notin_(PENDING_ACCOUNT)))
    raise ValueError(name)


def counts(db: Session, scope=None) -> dict:
    """Live counts straight from the database. total = every record that is not archived."""
    base = select(func.count()).select_from(Student).outerjoin(User, User.student_id == Student.student_id)
    if scope is not None:
        base = base.where(scope)
    out = {k: int(db.scalar(base.where(lifecycle_condition(k))) or 0) for k in LIFECYCLES}
    out["total"] = out["pending"] + out["active"] + out["inactive"]
    out["all_records"] = out["total"] + out["archived"]
    return out


# ------------------------------------------------------------------ mentor assignment history
def record_assignment(db: Session, st: Student, new_mentor_id: Optional[int], actor_id: Optional[int] = None, reason: str = "") -> bool:
    """Close the open history row and open a new one. Returns True when the mentor actually changed."""
    now = datetime.utcnow()
    open_row = db.scalar(select(MentorAssignment).where(MentorAssignment.student_id == st.student_id, MentorAssignment.unassigned_at.is_(None)))
    if open_row and open_row.mentor_id == new_mentor_id:
        return False
    if open_row is None and new_mentor_id is None and st.mentor_id is None:
        return False
    if open_row:
        open_row.unassigned_at = now
    if new_mentor_id is not None:
        m = db.get(User, new_mentor_id)
        db.add(MentorAssignment(student_id=st.student_id, mentor_id=new_mentor_id, mentor_name=m.full_name if m else "",
                                assigned_at=now, assigned_by=actor_id, reason=reason))
    st.mentor_id = new_mentor_id
    return True


def backfill_assignment_history(db: Session):
    """Old databases: give every currently assigned student one open history row (idempotent)."""
    have = set(db.scalars(select(MentorAssignment.student_id).distinct()))
    for st in db.scalars(select(Student).where(Student.mentor_id.is_not(None))):
        if st.student_id in have:
            continue
        m = db.get(User, st.mentor_id)
        db.add(MentorAssignment(student_id=st.student_id, mentor_id=st.mentor_id, mentor_name=m.full_name if m else "",
                                assigned_at=st.registered_at or datetime.utcnow(), reason="existing assignment"))
    db.flush()


# ------------------------------------------------------------------ archive / restore / delete
def archive_student(db: Session, st: Student, actor_id: Optional[int], reason: str = "") -> None:
    if st.status == "archived":
        return
    st.status_before_archive, st.status = st.status, "archived"
    st.archived_at, st.archived_by, st.archive_reason = datetime.utcnow(), actor_id, (reason or None)
    for u in db.scalars(select(User).where(User.student_id == st.student_id, User.role == "student")):
        u.is_active = False  # sign-in policy: archived students cannot log in; their account row is kept


def restore_student(db: Session, st: Student) -> None:
    if st.status != "archived":
        return
    prev = st.status_before_archive if st.status_before_archive in ("new", "active", "left") else None
    st.status = prev or ("active" if db.get(Prediction, st.student_id) else "new")
    st.archived_at = st.archived_by = st.archive_reason = st.status_before_archive = None
    for u in db.scalars(select(User).where(User.student_id == st.student_id, User.role == "student")):
        u.is_active = st.status != "left"


STUDENT_CHILD_TABLES = (StudentSkill, Prediction, Intervention, ChatMessage, RecommendationLog, MentorAssessment, JobMatchLog,
                        MentorNote, StudentFeedback, AssessmentResult, WeeklyMetric, MentorAssignment, MentorFollowUp)


def delete_student_permanently(db: Session, st: Student) -> dict:
    """Irreversible. Removes the student, every dependent row and the student's own sign-in account.

    Deleted explicitly (not relying on database cascades, which SQLite leaves off by default). The audit log
    keeps only the student id and the fact of deletion - no name, e-mail or scores.
    """
    removed = {}
    removed["email_outbox"] = db.execute(delete(EmailOutbox).where(EmailOutbox.to_email == st.email)).rowcount or 0  # queued mails hold the address and an activation link
    for model in STUDENT_CHILD_TABLES:
        res = db.execute(delete(model).where(model.student_id == st.student_id))
        removed[model.__tablename__] = res.rowcount or 0
    for u in db.scalars(select(User).where(User.student_id == st.student_id, User.role == "student")).all():
        db.execute(delete(Invitation).where(Invitation.user_id == u.id))
        db.execute(delete(UserActivity).where(UserActivity.user_id == u.id))
        db.delete(u)
        removed["users"] = removed.get("users", 0) + 1
    db.expire(st)
    db.delete(st)
    return removed


def delete_staff_user(db: Session, u: User, actor_id: Optional[int] = None) -> int:
    """Irreversible. Removes a mentor/admin account. Their students stay and become unassigned; notes, feedback and history they
    wrote keep the author's name as text. Returns how many students lost their mentor."""
    freed = 0
    for st in db.scalars(select(Student).where(Student.mentor_id == u.id)).all():
        if record_assignment(db, st, None, actor_id, "mentor deleted"):
            freed += 1
    db.execute(delete(CohortMentor).where(CohortMentor.mentor_id == u.id))
    db.execute(delete(MentorCourse).where(MentorCourse.mentor_id == u.id))
    db.execute(delete(Notification).where(Notification.user_id == u.id))
    db.execute(delete(Invitation).where(Invitation.user_id == u.id))
    db.execute(delete(UserActivity).where(UserActivity.user_id == u.id))
    db.execute(delete(EmailOutbox).where(EmailOutbox.to_email == u.email))
    for other in db.scalars(select(User).where(User.created_by == u.id)).all():
        other.created_by = None
    db.expire(u)
    db.delete(u)
    return freed


def delete_cohort(db: Session, c: Cohort) -> int:
    """Irreversible. Deletes the cohort AND every student in it (with all their data and sign-ins). Returns how many students."""
    n = 0
    for st in db.scalars(select(Student).where(or_(Student.cohort_id == c.id, Student.cohort == c.name))).all():
        delete_student_permanently(db, st)
        n += 1
    db.flush()
    db.execute(delete(CohortMentor).where(CohortMentor.cohort_id == c.id))
    db.delete(c)
    return n
