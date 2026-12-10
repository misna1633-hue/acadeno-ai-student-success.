"""Admin: Student Management and Cohort lifecycle (archive, restore, controlled permanent deletion)."""
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .. import audit, cohort_duration, lifecycle
from ..db import get_db
from ..models import Cohort, MentorAssignment, Prediction, Student, User
from ..rbac import admin_user, scope_condition, staff_user
from ..validators import clean_email
from .registry import proper_name

router = APIRouter(prefix="/api/manage", tags=["student-management"])


def _ip(r: Request) -> str:
    return r.client.host if r.client else ""


def _user(db: Session, st: Student) -> Optional[User]:
    return db.scalar(select(User).where(User.student_id == st.student_id, User.role == "student"))


def _item(st: Student, user: Optional[User], mentor_name: Optional[str]) -> dict:
    lc = lifecycle.lifecycle_of(st.status, user.account_status if user else None)
    return {"student_id": st.student_id, "name": st.name, "email": st.email, "course": st.course, "cohort": st.cohort,
            "cohort_id": st.cohort_id, "mentor_id": st.mentor_id, "mentor_name": mentor_name, "lifecycle": lc,
            "lifecycle_label": lifecycle.LABELS[lc], "status": st.status, "registered_at": st.registered_at.date().isoformat() if st.registered_at else None,
            "archived_at": st.archived_at.date().isoformat() if st.archived_at else None, "archive_reason": st.archive_reason,
            "left_reason": st.left_reason, "data_source": st.data_source}


def _get(db: Session, sid: str) -> Student:
    st = db.get(Student, sid)
    if not st:
        raise HTTPException(404, "Student not found")
    return st


# ------------------------------------------------------------------ summary + list
@router.get("/summary")
def summary(course: Optional[str] = None, cohort_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    """Live lifecycle counts (optionally for one course / cohort). Admins see everything; a mentor sees only their own scope."""
    scope = scope_condition(db, user)
    extra = [c for c in (Student.course == course if course else None, Student.cohort_id == cohort_id if cohort_id else None) if c is not None]
    if extra:
        scope = and_(*extra) if scope is None else and_(scope, *extra)
    return lifecycle.counts(db, scope)


@router.get("/students")
def list_students(q: Optional[str] = None, course: Optional[str] = None, cohort_id: Optional[int] = None,
                  mentor_id: Optional[int] = None, unassigned: bool = False,
                  lifecycle_status: str = Query("not_archived", alias="status", pattern="^(not_archived|all|pending|active|inactive|archived)$"),
                  sort: str = "name", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                  db: Session = Depends(get_db), _: User = Depends(admin_user)):
    """Archived students are hidden unless `status=archived` or `status=all` is asked for explicitly."""
    conds = []
    if lifecycle_status == "not_archived":
        conds.append(Student.status != "archived")
    elif lifecycle_status != "all":
        conds.append(lifecycle.lifecycle_condition(lifecycle_status))
    if q and q.strip():
        like = f"%{q.strip()}%"
        conds.append(or_(Student.name.ilike(like), Student.student_id.ilike(like), Student.email.ilike(like)))
    if course:
        conds.append(Student.course == course)
    if cohort_id:
        conds.append(Student.cohort_id == cohort_id)
    if unassigned:
        conds.append(Student.mentor_id.is_(None))
    elif mentor_id:
        conds.append(Student.mentor_id == mentor_id)
    base = select(Student).outerjoin(User, User.student_id == Student.student_id).where(*conds)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    order = {"name": Student.name, "id": Student.student_id, "registered": Student.registered_at.desc()}.get(sort, Student.name)
    rows = db.scalars(base.order_by(order, Student.student_id).offset((page - 1) * page_size).limit(page_size)).unique().all()
    mentors = {i: n for i, n in db.execute(select(User.id, User.full_name).where(User.role == "mentor")).all()}
    users = {u.student_id: u for u in db.scalars(select(User).where(User.role == "student", User.student_id.in_([r.student_id for r in rows])))} if rows else {}
    months = dict(db.execute(select(Cohort.id, Cohort.duration_months)).all())
    return {"total": int(total or 0), "page": page, "page_size": page_size, "counts": lifecycle.counts(db),
            "items": [{**_item(r, users.get(r.student_id), mentors.get(r.mentor_id)), "cohort_duration_months": months.get(r.cohort_id)} for r in rows]}


@router.get("/students/{sid}")
def detail(sid: str, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    st = _get(db, sid)
    user = _user(db, st)
    mentors = {i: n for i, n in db.execute(select(User.id, User.full_name).where(User.role == "mentor")).all()}
    hist = db.scalars(select(MentorAssignment).where(MentorAssignment.student_id == sid).order_by(MentorAssignment.assigned_at.desc(), MentorAssignment.id.desc())).all()
    p = db.get(Prediction, sid)
    return {**_item(st, user, mentors.get(st.mentor_id)),
            "account_status": user.account_status if user else None, "last_login_at": user.last_login_at.isoformat() if user and user.last_login_at else None,
            "academic": {"attendance_pct": st.attendance_pct, "average_marks": st.average_marks, "readiness_score": p.readiness_score if p else None,
                         "readiness_band": p.readiness_band if p else None},
            "mentor_history": [{"mentor_id": h.mentor_id, "mentor_name": h.mentor_name or mentors.get(h.mentor_id, "Removed mentor"),
                                "assigned_at": h.assigned_at.isoformat(), "unassigned_at": h.unassigned_at.isoformat() if h.unassigned_at else None,
                                "reason": h.reason} for h in hist]}


# ------------------------------------------------------------------ edit / mentor / status
class StudentPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    email: Optional[str] = Field(None, max_length=160)
    course: Optional[str] = Field(None, min_length=1, max_length=60)
    cohort_id: Optional[int] = None


@router.patch("/students/{sid}")
def edit_student(sid: str, body: StudentPatch, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    st = _get(db, sid)
    if st.status == "archived":
        raise HTTPException(409, "Restore this student before editing.")
    user = _user(db, st)
    if body.name is not None:
        st.name = proper_name(body.name)
        if user:
            user.full_name = st.name
    if body.course is not None:
        st.course = body.course.strip()
    if body.email is not None:
        email = clean_email(body.email)
        if email != st.email:
            if db.scalar(select(Student.student_id).where(Student.email == email, Student.student_id != sid)) or \
               db.scalar(select(User.id).where(User.email == email, *([User.id != user.id] if user else []))):
                raise HTTPException(409, "This e-mail is already in use.")
            st.email = email
            if user:
                user.email = email
    if body.cohort_id is not None:
        c = db.get(Cohort, body.cohort_id) if body.cohort_id else None
        if body.cohort_id and (not c or c.status == "archived"):
            raise HTTPException(422, "Choose an existing, non-archived cohort.")
        st.cohort_id, st.cohort = (c.id, c.name) if c else (None, "Unassigned")
    db.commit()
    audit.log(db, actor, "student_edited", "student", sid, body.model_dump(exclude_none=True), _ip(request))
    return detail(sid, db, actor)


class MentorChange(BaseModel):
    mentor_id: Optional[int] = None  # null = remove the mentor
    reason: str = Field("", max_length=120)


@router.post("/students/{sid}/mentor")
def change_mentor(sid: str, body: MentorChange, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    st = _get(db, sid)
    if st.status == "archived":
        raise HTTPException(409, "Restore this student before changing their mentor.")
    if body.mentor_id is not None:
        m = db.get(User, body.mentor_id)
        if not m or m.role != "mentor" or not m.is_active or m.account_status == "deactivated":
            raise HTTPException(422, "Choose an existing, active mentor.")
    changed = lifecycle.record_assignment(db, st, body.mentor_id, actor.id, body.reason.strip() or "reassigned by admin")
    db.commit()
    if changed:
        audit.log(db, actor, "mentor_changed", "student", sid, {"mentor_id": body.mentor_id}, _ip(request))
    return detail(sid, db, actor)


class ReasonIn(BaseModel):
    reason: str = Field("", max_length=255)


@router.post("/students/{sid}/deactivate")
def deactivate(sid: str, body: ReasonIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """Inactive: sign-in blocked, history kept, can be reactivated. Not the same as archived."""
    st = _get(db, sid)
    if st.status != "archived" and st.status != "left":
        st.status, st.left_at, st.left_reason = "left", datetime.utcnow(), body.reason.strip() or None
        u = _user(db, st)
        if u:
            u.is_active = False
        db.commit()
        audit.log(db, actor, "student_deactivated", "student", sid, {"reason": body.reason}, _ip(request))
    elif st.status == "archived":
        raise HTTPException(409, "This student is archived. Restore them first.")
    return detail(sid, db, actor)


@router.post("/students/{sid}/reactivate")
def reactivate(sid: str, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    st = _get(db, sid)
    if st.status != "left":
        raise HTTPException(409, "Only inactive students can be reactivated.")
    st.status = "active" if db.get(Prediction, sid) else "new"
    st.left_at = st.left_reason = None
    u = _user(db, st)
    if u:
        u.is_active = True
    db.commit()
    audit.log(db, actor, "student_reactivated", "student", sid, None, _ip(request))
    return detail(sid, db, actor)


@router.post("/students/{sid}/archive")
def archive(sid: str, body: ReasonIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    st = _get(db, sid)
    if st.status == "archived":
        raise HTTPException(409, "This student is already archived.")
    lifecycle.archive_student(db, st, actor.id, body.reason.strip())
    db.commit()
    audit.log(db, actor, "student_archived", "student", sid, {"reason": body.reason}, _ip(request))
    return detail(sid, db, actor)


@router.post("/students/{sid}/restore")
def restore(sid: str, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    st = _get(db, sid)
    if st.status != "archived":
        raise HTTPException(409, "This student is not archived.")
    if st.cohort_id and (c := db.get(Cohort, st.cohort_id)) and c.status == "archived":
        raise HTTPException(409, "This student's cohort is archived. Restore the cohort first.")
    lifecycle.restore_student(db, st)
    db.commit()
    audit.log(db, actor, "student_restored", "student", sid, None, _ip(request))
    return detail(sid, db, actor)


class DeleteIn(BaseModel):
    confirm_student_id: str = Field(min_length=1)
    acknowledge: bool = False


@router.post("/students/{sid}/delete-permanently")
def delete_permanently(sid: str, body: DeleteIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """Irreversible erasure (privacy / right-to-erasure requests). Guard rails: admin only, the student must already be
    archived, the admin must type the student id and tick the acknowledgement. The audit log keeps the id only."""
    st = _get(db, sid)
    if st.status != "archived":
        raise HTTPException(409, "Archive the student first. Only archived students can be permanently deleted.")
    if body.confirm_student_id.strip() != sid or not body.acknowledge:
        raise HTTPException(422, "Type the student ID and confirm that you understand the deletion cannot be undone.")
    removed = lifecycle.delete_student_permanently(db, st)
    db.commit()
    audit.log(db, actor, "student_deleted_permanently", "student", sid, {"removed_rows": removed}, _ip(request))
    return {"deleted": sid, "removed_rows": removed}


# ------------------------------------------------------------------ cohort lifecycle
TRANSITIONS = {("active", "completed"), ("completed", "active"), ("completed", "archived"), ("archived", "completed")}


class CohortStatusIn(BaseModel):
    status: str = Field(pattern="^(active|completed|archived)$")


class CohortEdit(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    description: Optional[str] = Field(None, max_length=255)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    duration_months: Optional[int] = Field(None, description="3 or 6; 0 = clear (custom dates)")


def _cohort_stats(db: Session, c: Cohort) -> dict:
    rows = db.execute(select(Student.status, func.count()).where(Student.cohort_id == c.id).group_by(Student.status)).all()
    by = {k: int(v) for k, v in rows}
    avg = db.execute(select(func.avg(Student.attendance_pct), func.avg(Student.average_marks), func.avg(Prediction.readiness_score))
                     .select_from(Student).outerjoin(Prediction, Prediction.student_id == Student.student_id)
                     .where(Student.cohort_id == c.id, Student.status.in_(("active", "archived")))).one()
    courses = sorted(db.scalars(select(Student.course).where(Student.cohort_id == c.id).distinct()).all())
    return {"id": c.id, "name": c.name, "description": c.description, "status": c.status,
            "start_date": c.start_date.isoformat() if c.start_date else None, "end_date": c.end_date.isoformat() if c.end_date else None,
            "duration_months": c.duration_months,
            "completed_at": c.completed_at.date().isoformat() if c.completed_at else None,
            "archived_at": c.archived_at.date().isoformat() if c.archived_at else None,
            "courses": courses,
            "students_total": sum(by.values()), "students_archived": by.get("archived", 0),
            "students_current": sum(v for k, v in by.items() if k != "archived"),
            "students_active": by.get("active", 0) + by.get("new", 0),
            "students_inactive": by.get("left", 0),
            "avg_attendance": round(avg[0], 1) if avg[0] is not None else None,
            "avg_marks": round(avg[1], 1) if avg[1] is not None else None,
            "avg_readiness": round(avg[2], 1) if avg[2] is not None else None}


@router.get("/cohorts")
def list_cohorts(include_archived: bool = True, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    q = select(Cohort).order_by(Cohort.created_at.desc(), Cohort.name)
    if not include_archived:
        q = q.where(Cohort.status != "archived")
    return [_cohort_stats(db, c) for c in db.scalars(q).all()]


@router.get("/cohorts/{cid}")
def cohort_detail(cid: int, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    c = db.get(Cohort, cid)
    if not c:
        raise HTTPException(404, "Cohort not found")
    studs = db.scalars(select(Student).where(Student.cohort_id == cid).order_by(Student.name)).all()
    users = {u.student_id: u for u in db.scalars(select(User).where(User.role == "student", User.student_id.in_([s.student_id for s in studs])))} if studs else {}
    mentors = {i: n for i, n in db.execute(select(User.id, User.full_name).where(User.role == "mentor")).all()}
    return {**_cohort_stats(db, c), "students": [_item(s, users.get(s.student_id), mentors.get(s.mentor_id)) for s in studs]}


@router.patch("/cohorts/{cid}")
def edit_cohort(cid: int, body: CohortEdit, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    c = db.get(Cohort, cid)
    if not c:
        raise HTTPException(404, "Cohort not found")
    if c.status == "archived":
        raise HTTPException(409, "Restore this cohort before editing it.")
    if body.name and body.name.strip() != c.name:
        if db.scalar(select(Cohort.id).where(Cohort.name == body.name.strip())):
            raise HTTPException(409, "A cohort with this name already exists.")
        c.name = body.name.strip()
        for s in db.scalars(select(Student).where(Student.cohort_id == c.id)):
            s.cohort = c.name
    if body.description is not None:
        c.description = body.description
    try:
        cohort_duration.apply(c, body.start_date, body.duration_months, body.end_date)
    except ValueError as e:
        raise HTTPException(422, str(e))
    db.commit()
    audit.log(db, actor, "cohort_edited", "cohort", cid, body.model_dump(mode="json", exclude_none=True), _ip(request))
    return _cohort_stats(db, c)


class CohortDelete(BaseModel):
    confirm_name: str = ""


@router.delete("/cohorts/{cid}")
def delete_cohort(cid: int, body: CohortDelete, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """Admin: permanently delete a cohort together with every student in it. Type the cohort name to confirm."""
    c = db.get(Cohort, cid)
    if not c:
        raise HTTPException(404, "Cohort not found")
    if body.confirm_name.strip() != c.name:
        raise HTTPException(422, "Type the cohort name exactly to confirm the deletion.")
    name = c.name
    n = lifecycle.delete_cohort(db, c)
    db.commit()
    audit.log(db, actor, "cohort_deleted", "cohort", cid, {"name": name, "students_deleted": n}, _ip(request))
    return {"deleted": cid, "students_deleted": n, "message": f"Deleted cohort {name} and {n} student(s)."}


@router.post("/cohorts/{cid}/status")
def cohort_status(cid: int, body: CohortStatusIn, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """active <-> completed <-> archived. Archiving archives every student of the cohort (records and analytics history
    are kept); restoring brings back exactly those students. Nothing is ever deleted here."""
    c = db.get(Cohort, cid)
    if not c:
        raise HTTPException(404, "Cohort not found")
    if c.status == body.status:
        return _cohort_stats(db, c)
    if (c.status, body.status) not in TRANSITIONS:
        raise HTTPException(409, "A cohort must be marked Completed before it can be archived." if body.status == "archived"
                            else f"Cannot move a cohort from {c.status} to {body.status}.")
    marker = f"Cohort archived: {c.name}"
    moved = 0
    if body.status == "archived":
        for s in db.scalars(select(Student).where(Student.cohort_id == cid, Student.status != "archived")):
            lifecycle.archive_student(db, s, actor.id, marker)
            moved += 1
        c.archived_at = datetime.utcnow()
    elif c.status == "archived":
        for s in db.scalars(select(Student).where(Student.cohort_id == cid, Student.status == "archived", Student.archive_reason == marker)):
            lifecycle.restore_student(db, s)
            moved += 1
        c.archived_at = None
    if body.status == "completed":
        c.completed_at = c.completed_at or datetime.utcnow()
    if body.status == "active":
        c.completed_at = None
    c.status = body.status
    db.commit()
    audit.log(db, actor, "cohort_status_changed", "cohort", cid, {"status": body.status, "students_affected": moved}, _ip(request))
    return {**_cohort_stats(db, c), "students_affected": moved}
