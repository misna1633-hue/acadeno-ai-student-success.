"""Cohorts, mentor assignment, mentor notes / follow-ups, invitation waves, e-mail status and the audit log."""
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, cohort_duration, invitations, lifecycle
from ..db import get_db
from ..models import AuditLog, Cohort, CohortMentor, EmailOutbox, Invitation, MentorCourse, MentorNote, Student, User
from ..rbac import admin_user, ensure_access, scope_condition, staff_user
from .registry import deliver_in_background

router = APIRouter(prefix="/api", tags=["management"])


def _ip(r: Request) -> str:
    return r.client.host if r.client else ""


# ----------------------------------------------------------------------------- cohorts
class CohortIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    duration_months: Optional[int] = Field(None, description="3 or 6; empty = custom dates")


class CohortPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    duration_months: Optional[int] = Field(None, description="3 or 6; 0 = clear (custom dates)")


def _cohort_out(db: Session, c: Cohort) -> dict:
    courses = sorted(db.scalars(select(Student.course).where(Student.cohort_id == c.id, Student.status != "archived").distinct()).all())
    n = db.scalar(select(func.count()).select_from(Student).where(Student.cohort_id == c.id, Student.status.notin_(("left", "archived"))))
    return {"id": c.id, "name": c.name, "status": c.status, "start_date": c.start_date.isoformat() if c.start_date else None,
            "end_date": c.end_date.isoformat() if c.end_date else None, "duration_months": c.duration_months, "students": int(n or 0),
            "courses": courses}


@router.get("/cohorts")
def list_cohorts(db: Session = Depends(get_db), user: User = Depends(staff_user)):
    q = select(Cohort).order_by(Cohort.name)
    if user.role == "mentor":
        # a mentor sees every cohort that contains students they teach (their courses span several cohorts)
        mine = select(Student.cohort_id).where(scope_condition(db, user), Student.cohort_id.is_not(None))
        q = q.where(Cohort.id.in_(mine))
    return [_cohort_out(db, c) for c in db.scalars(q).all()]


@router.post("/cohorts")
def create_cohort(body: CohortIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    if cohort_duration.find(db, body.name):
        raise HTTPException(409, "A cohort with this name already exists.")
    c = Cohort(name=body.name.strip())
    try:
        cohort_duration.apply(c, body.start_date, body.duration_months, body.end_date)
    except ValueError as e:
        raise HTTPException(422, str(e))
    db.add(c)
    db.flush()
    db.commit()
    audit.log(db, actor, "cohort_created", "cohort", c.id, {"name": c.name}, _ip(request))
    return _cohort_out(db, c)


@router.patch("/cohorts/{cid}")
def update_cohort(cid: int, body: CohortPatch, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    c = db.get(Cohort, cid)
    if not c:
        raise HTTPException(404, "Cohort not found")
    try:
        cohort_duration.apply(c, body.start_date, body.duration_months, body.end_date)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if body.name and body.name.strip() != c.name:
        if db.scalar(select(Cohort.id).where(Cohort.name == body.name.strip())):
            raise HTTPException(409, "A cohort with this name already exists.")
        c.name = body.name.strip()
        for s in db.scalars(select(Student).where(Student.cohort_id == c.id)).all():
            s.cohort = c.name  # keep the legacy text column in step
    db.commit()
    audit.log(db, actor, "cohort_updated", "cohort", c.id, body.model_dump(mode="json", exclude_none=True), _ip(request))
    return _cohort_out(db, c)


class AssignIn(BaseModel):
    student_ids: List[str] = Field(min_length=1, max_length=500)
    mentor_id: Optional[int] = None  # null = unassign
    cohort_id: Optional[int] = None


@router.post("/students/assign")
def assign_students(body: AssignIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    if body.mentor_id is not None:
        m = db.get(User, body.mentor_id)
        if not m or m.role != "mentor":
            raise HTTPException(422, "mentor_id must belong to a mentor.")
    cohort = db.get(Cohort, body.cohort_id) if body.cohort_id else None
    if body.cohort_id and not cohort:
        raise HTTPException(422, "Unknown cohort.")
    rows = db.scalars(select(Student).where(Student.student_id.in_(body.student_ids))).all()
    for s in rows:
        if s.status == "archived":
            continue  # archived records are frozen until restored
        lifecycle.record_assignment(db, s, body.mentor_id, actor.id, "bulk assignment")
        if cohort:
            s.cohort_id, s.cohort = cohort.id, cohort.name
    if body.mentor_id is not None and rows:
        from . import notifications
        n = len([s for s in rows if s.status != "archived"])
        if n:
            notifications.add(db, body.mentor_id, f"{n} student(s) assigned to you" if n > 1 else f"New student assigned to you: {rows[0].name} ({rows[0].student_id})", "/students", "assignment")
    db.commit()
    audit.log(db, actor, "students_assigned", "student", "", {"count": len(rows), "mentor_id": body.mentor_id, "cohort_id": body.cohort_id}, _ip(request))
    return {"updated": len(rows)}


def _mentor_out(db: Session, m: User) -> dict:
    courses = sorted(db.scalars(select(MentorCourse.course).where(MentorCourse.mentor_id == m.id)).all())
    cohort_rows = db.execute(select(Cohort.id, Cohort.name).join(CohortMentor, CohortMentor.cohort_id == Cohort.id).where(CohortMentor.mentor_id == m.id).order_by(Cohort.name)).all()
    cids = [c[0] for c in cohort_rows]
    if courses and cids:
        cond = (Student.mentor_id == m.id) | (Student.course.in_(courses) & Student.cohort_id.in_(cids))
    else:
        cond = (Student.mentor_id == m.id) | (Student.course.in_(courses) if courses else Student.cohort_id.in_(cids) if cids else False)
    live = Student.status == "active"
    n = db.scalar(select(func.count()).select_from(Student).where(cond, live))
    cohorts = db.scalar(select(func.count(Student.cohort_id.distinct())).where(cond, Student.status != "archived"))
    return {"id": m.id, "name": m.full_name, "email": m.email, "students": int(n or 0), "cohorts": int(cohorts or 0), "courses": courses,
            "cohort_ids": cids, "cohort_names": [c[1] for c in cohort_rows],
            "can_import": bool(m.can_import), "is_active": bool(m.is_active),
            "employee_id": m.employee_id, "department": m.department}


@router.get("/mentors")
def list_mentors(db: Session = Depends(get_db), user: User = Depends(staff_user)):
    """Admin: all mentors with load. Mentor: only themselves."""
    q = select(User).where(User.role == "mentor").order_by(User.full_name)
    if user.role == "mentor":
        q = q.where(User.id == user.id)
    return [_mentor_out(db, m) for m in db.scalars(q).all()]


def known_courses(db: Session) -> list:
    from ..ml.catalog import COURSE_BASE
    return sorted(set(db.scalars(select(Student.course).where(Student.course != "Unassigned").distinct()).all()) | set(COURSE_BASE))


@router.get("/courses")
def list_courses(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    return known_courses(db)


class CoursesIn(BaseModel):
    courses: List[str] = Field(max_length=20)


def set_mentor_courses(db: Session, mentor_id: int, courses: List[str]):
    clean = sorted({c.strip() for c in courses if c and c.strip()})
    unknown = [c for c in clean if c not in known_courses(db)]
    if unknown:
        raise HTTPException(422, f"Unknown course: {', '.join(unknown)}")
    for row in db.scalars(select(MentorCourse).where(MentorCourse.mentor_id == mentor_id)).all():
        db.delete(row)
    db.flush()
    for c in clean:
        db.add(MentorCourse(mentor_id=mentor_id, course=c))


class CohortsIn(BaseModel):
    cohort_ids: List[int] = Field(max_length=50)


def set_mentor_cohorts(db: Session, mentor_id: int, cohort_ids: List[int]):
    ids = sorted(set(cohort_ids))
    found = {c.id for c in db.scalars(select(Cohort).where(Cohort.id.in_(ids)))} if ids else set()
    if set(ids) - found:
        raise HTTPException(422, "Unknown cohort.")
    for row in db.scalars(select(CohortMentor).where(CohortMentor.mentor_id == mentor_id)).all():
        db.delete(row)
    db.flush()
    for cid in ids:
        db.add(CohortMentor(cohort_id=cid, mentor_id=mentor_id))


def tell_mentor_cohorts(db: Session, mentor: User, cohort_ids: List[int]):
    """Bell notice for the mentor: the cohort(s) they now work with."""
    from . import notifications
    names = [c.name for c in db.scalars(select(Cohort).where(Cohort.id.in_(cohort_ids)))] if cohort_ids else []
    if names:
        notifications.add(db, mentor.id, f"You have been assigned to cohort{'s' if len(names) > 1 else ''}: {', '.join(sorted(names))}", "/students", "assignment")


@router.put("/mentors/{mid}/cohorts")
def update_mentor_cohorts(mid: int, body: CohortsIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """Assign the cohort(s) a mentor works with. With courses set, the mentor sees those courses within these cohorts."""
    m = db.get(User, mid)
    if not m or m.role != "mentor":
        raise HTTPException(404, "Mentor not found")
    if not body.cohort_ids:
        raise HTTPException(422, "A mentor needs at least one cohort.")
    set_mentor_cohorts(db, mid, body.cohort_ids)
    tell_mentor_cohorts(db, m, body.cohort_ids)
    db.commit()
    audit.log(db, actor, "mentor_cohorts_set", "user", mid, {"cohort_ids": body.cohort_ids}, _ip(request))
    return _mentor_out(db, m)


@router.put("/mentors/{mid}/courses")
def update_mentor_courses(mid: int, body: CoursesIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """Assign the courses a mentor trains. The mentor then sees those students in every cohort."""
    m = db.get(User, mid)
    if not m or m.role != "mentor":
        raise HTTPException(404, "Mentor not found")
    set_mentor_courses(db, mid, body.courses)
    db.commit()
    audit.log(db, actor, "mentor_courses_set", "user", mid, {"courses": body.courses}, _ip(request))
    return _mentor_out(db, m)


# ----------------------------------------------------------------------------- mentor notes
class NoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=2000)
    follow_up_on: Optional[date] = None


class NotePatch(BaseModel):
    status: Optional[str] = Field(None, pattern="^(open|done)$")
    note: Optional[str] = Field(None, min_length=1, max_length=2000)
    follow_up_on: Optional[date] = None


def _note_out(n: MentorNote) -> dict:
    return {"id": n.id, "student_id": n.student_id, "author": n.author_name, "note": n.note, "status": n.status,
            "follow_up_on": n.follow_up_on.isoformat() if n.follow_up_on else None, "created_at": n.created_at.isoformat(timespec="minutes")}


@router.get("/students/{student_id}/notes")
def list_notes(student_id: str, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    ensure_access(db, user, student_id)
    return [_note_out(n) for n in db.scalars(select(MentorNote).where(MentorNote.student_id == student_id).order_by(MentorNote.id.desc())).all()]


@router.post("/students/{student_id}/notes")
def add_note(student_id: str, body: NoteIn, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    ensure_access(db, user, student_id)
    n = MentorNote(student_id=student_id, author_id=user.id, author_name=user.full_name, note=body.note.strip(), follow_up_on=body.follow_up_on)
    db.add(n)
    db.commit()
    return _note_out(n)


@router.patch("/notes/{nid}")
def update_note(nid: int, body: NotePatch, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    n = db.get(MentorNote, nid)
    if not n:
        raise HTTPException(404, "Note not found")
    ensure_access(db, user, n.student_id)
    if user.role == "mentor" and n.author_id != user.id:
        raise HTTPException(403, "You can only edit your own notes.")
    for k in ("status", "note", "follow_up_on"):
        v = getattr(body, k)
        if v is not None:
            setattr(n, k, v.strip() if isinstance(v, str) and k == "note" else v)
    db.commit()
    return _note_out(n)


@router.get("/follow-ups")
def my_follow_ups(db: Session = Depends(get_db), user: User = Depends(staff_user)):
    """Open follow-ups for the students in the caller's scope, soonest first."""
    q = select(MentorNote, Student.name).join(Student, Student.student_id == MentorNote.student_id).where(
        MentorNote.status == "open", MentorNote.follow_up_on.is_not(None))
    sc = scope_condition(db, user)
    if sc is not None:
        q = q.where(sc)
    rows = db.execute(q.order_by(MentorNote.follow_up_on).limit(100)).all()
    today = date.today()
    return [{**_note_out(n), "student_name": nm, "overdue": n.follow_up_on < today} for n, nm in rows]


# ----------------------------------------------------------------------------- invitations (admin)
class WaveIn(BaseModel):
    cohort_id: Optional[int] = None
    student_ids: Optional[List[str]] = None
    wave: Optional[str] = Field(None, max_length=60)
    limit: int = Field(200, ge=1, le=1000)


@router.post("/invitations/send-wave")
def send_wave(body: WaveIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """Invite pending student accounts in controlled waves (one cohort, or an explicit list)."""
    q = select(User).join(Student, Student.student_id == User.student_id).where(
        User.role == "student", User.account_status == "pending", User.is_active == True, Student.status.notin_(("left", "archived")))  # noqa: E712
    if body.cohort_id:
        q = q.where(Student.cohort_id == body.cohort_id)
    if body.student_ids:
        q = q.where(Student.student_id.in_(body.student_ids))
    users = db.scalars(q.limit(body.limit)).all()
    for u in users:
        invitations.create_invitation(db, u, created_by=actor.id, wave=body.wave)
    db.commit()
    audit.log(db, actor, "invitation_wave_sent", "invitation", "", {"count": len(users), "wave": body.wave, "cohort_id": body.cohort_id}, _ip(request))
    if users:
        bg.add_task(deliver_in_background)
    return {"queued": len(users), "message": f"{len(users)} invitation(s) queued." if users else "No pending accounts matched."}


@router.get("/invitations/summary")
def invitation_summary(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    accounts = dict(db.execute(select(User.account_status, func.count()).group_by(User.account_status)).all())
    expired = db.scalar(select(func.count()).select_from(Invitation).join(User, User.id == Invitation.user_id).where(
        Invitation.status == "pending", Invitation.expires_at < datetime.utcnow(), User.account_status == "invited"))
    mail = dict(db.execute(select(EmailOutbox.status, func.count()).group_by(EmailOutbox.status)).all())
    failed = db.execute(select(EmailOutbox.id, EmailOutbox.to_email, EmailOutbox.last_error, EmailOutbox.attempts)
                        .where(EmailOutbox.status == "failed").order_by(EmailOutbox.id.desc()).limit(20)).all()
    return {"accounts": {k: int(accounts.get(k, 0)) for k in ("pending", "invited", "active", "deactivated")},
            "expired_invitations": int(expired or 0), "email": {k: int(mail.get(k, 0)) for k in ("pending", "sent", "failed")},
            "failed_emails": [{"id": i, "to": t, "error": e, "attempts": a} for i, t, e, a in failed]}


@router.post("/invitations/retry-failed")
def retry_failed(bg: BackgroundTasks, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    n = 0
    for row in db.scalars(select(EmailOutbox).where(EmailOutbox.status == "failed")).all():
        row.status, row.attempts = "pending", 0
        n += 1
    db.commit()
    if n:
        bg.add_task(deliver_in_background)
    return {"requeued": n}


# ----------------------------------------------------------------------------- audit log
@router.get("/audit-logs")
def audit_logs(action: Optional[str] = None, actor: Optional[str] = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
               db: Session = Depends(get_db), _: User = Depends(admin_user)):
    conds = []
    if action:
        conds.append(AuditLog.action == action)
    if actor:
        conds.append(AuditLog.actor_name.ilike(f"%{actor}%"))
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conds))
    rows = db.scalars(select(AuditLog).where(*conds).order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "items": [{"id": r.id, "at": r.created_at.isoformat(timespec="seconds"), "actor": r.actor_name, "role": r.actor_role,
                                       "action": r.action, "target": f"{r.target_type} {r.target_id}".strip(), "detail": r.detail, "ip": r.ip} for r in rows]}
