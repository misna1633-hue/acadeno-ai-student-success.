"""Student registry (enrolment, sign-in, leave / reinstate) and system-user management."""
import secrets
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import audit, cohort_duration, emailer, invitations, lifecycle
from ..config import settings
from ..db import SessionLocal, get_db
from ..migrate import new_student
from ..models import Cohort, Intervention, Prediction, Student, User, UserActivity
from ..rbac import admin_user as admin_only
from ..rbac import can_manage_students, ensure_access, scope_condition, staff_user
from ..security import hash_password
from ..services import next_student_id
from ..validators import check_password, clean_email

router = APIRouter(prefix="/api/admin", tags=["registry"])


def proper_name(name: str) -> str:
    return " ".join(name.split()).title()


class RegistryIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=160)
    course: str = Field("", max_length=60)
    cohort: str = Field("", max_length=30)
    cohort_duration: Optional[int] = Field(None, description="3 or 6 months; used only when this creates a new cohort")
    mentor_id: Optional[int] = Field(None, description="Admin only: the mentor who will follow this student")


class RegistryEdit(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    email: Optional[str] = Field(None, max_length=160)
    course: Optional[str] = Field(None, max_length=60)
    cohort: Optional[str] = Field(None, max_length=30)
    cohort_duration: Optional[int] = None
    mentor_id: Optional[int] = Field(None, description="Admin only; 0 removes the mentor")


class LeaveIn(BaseModel):
    reason: str = Field("", max_length=255)


class SystemUserIn(BaseModel):
    email: str = Field(max_length=160)
    name: str = Field("", max_length=120)
    role: str = Field("admin", pattern="^(admin|mentor)$")
    can_import: bool = False
    can_add_students: bool = True
    employee_id: str = Field("", max_length=30)
    department: str = Field("", max_length=80)
    courses: List[str] = Field(default_factory=list, max_length=20)   # mentors: the courses they train
    cohort_ids: List[int] = Field(default_factory=list, max_length=50)   # mentors: the cohort(s) they work with (at least one)


def deliver_in_background():
    """Runs after the response is sent, with its own DB session."""
    with SessionLocal() as db:
        emailer.deliver_pending(db)


def _unusable_password() -> str:
    return hash_password(secrets.token_urlsafe(32))  # nobody knows it; the person sets their own via the invitation


def _dev_link(token: str):
    return f"{settings.APP_BASE_URL}/activate?token={token}" if (settings.DEMO_MODE and settings.EMAIL_BACKEND == "console") else None


def _cohort_for(db: Session, name: str, months: Optional[int] = None):
    """Finds the cohort or creates it. A new cohort gets the chosen duration (3 or 6 months), else the one its name implies (May/Sep = 3, Jul = 6)."""
    name = (name or "").strip()
    if not name or name == "Unassigned":
        return None
    c = cohort_duration.find(db, name)
    if c is None:
        c = Cohort(name=name)
        try:
            cohort_duration.apply(c, None, months if months else cohort_duration.suggest(name), None)
        except ValueError as e:
            raise HTTPException(422, str(e))
        db.add(c)
        db.flush()
    return c


def _student_user(db: Session, s: Student) -> Optional[User]:
    return db.scalar(select(User).where(User.email == s.email, User.role == "student"))


def _mentor_of(db: Session, mentor_id: int) -> User:
    m = db.get(User, mentor_id)
    if m is None or m.role != "mentor" or not m.is_active:
        raise HTTPException(422, "Choose an active mentor.")
    return m


def _tell_mentor(db: Session, mentor: User, students: list):
    """Queue a mail telling the mentor which student(s) they now follow (delivered in the background by the caller)."""
    from . import notifications
    for x in students:
        notifications.add(db, mentor.id, f"New student assigned to you: {x.name} ({x.student_id}), {x.course} · {x.cohort}", f"/students/{x.student_id}", "assignment")
    names = "\n".join(f"  - {x.name} ({x.student_id}), {x.course} · {x.cohort}" for x in students)
    emailer.queue_email(db, mentor.email, f"New student assigned to you: {students[0].name}" if len(students) == 1 else f"{len(students)} new students assigned to you",
                        f"Hello {mentor.full_name},\n\nYou have been assigned as mentor for:\n{names}\n\n"
                        f"Sign in to see their progress: {settings.APP_BASE_URL}/students\n", kind="assignment")


def _item(s: Student, active_days: int, months: Optional[int] = None, mentor: Optional[str] = None) -> dict:
    return {"student_id": s.student_id, "name": s.name, "email": s.email, "course": s.course, "cohort": s.cohort,
            "cohort_duration_months": months, "mentor_name": mentor,
            "status": s.status, "registered_at": s.registered_at.date().isoformat() if s.registered_at else None,
            "active_days": active_days, "left_at": s.left_at.date().isoformat() if s.left_at else None,
            "left_reason": s.left_reason}


# ------------------------------------------------------------------ student registry
@router.get("/registry")
def list_registry(q: Optional[str] = None, status: Optional[str] = None, page: int = Query(1, ge=1),
                  page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(staff_user)):
    conds = []
    scope = scope_condition(db, user)
    if scope is not None:
        conds.append(scope)
    if status in ("new", "active", "left"):
        conds.append(Student.status == status)
    elif status == "archived":
        if user.role != "admin":
            raise HTTPException(403, "Only admins can view archived students.")
        conds.append(Student.status == "archived")
    elif status == "enrolled":  # new + active (not left, not archived): used by the mentor page
        conds.append(Student.status.notin_(("left", "archived")))
    if status != "archived":
        conds.append(Student.status != "archived")  # archived students never appear in normal lists
    if q and q.strip():
        like = f"%{q.strip()}%"
        conds.append(or_(Student.name.ilike(like), Student.email.ilike(like), Student.student_id.ilike(like)))
    total = db.scalar(select(func.count()).select_from(Student).where(*conds))
    rows = db.scalars(select(Student).where(*conds).order_by(Student.registered_at.desc(), Student.student_id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    emails = [r.email for r in rows]
    active = dict(db.execute(select(User.email, func.count(UserActivity.id)).join(UserActivity, UserActivity.user_id == User.id)
                             .where(User.email.in_(emails)).group_by(User.email)).all()) if emails else {}
    counts = dict(db.execute(select(Student.status, func.count()).where(*([scope] if scope is not None else [])).group_by(Student.status)).all())
    months = dict(db.execute(select(Cohort.name, Cohort.duration_months)).all())
    mentors = dict(db.execute(select(User.id, User.full_name).where(User.role == "mentor")).all())
    return {"total": total, "page": page, "page_size": page_size,
            "counts": {k: int(counts.get(k, 0)) for k in ("new", "active", "left", "archived")},
            "items": [_item(r, int(active.get(r.email, 0)), months.get(r.cohort), mentors.get(r.mentor_id)) for r in rows]}


@router.post("/registry")
def save_student(body: RegistryIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), actor: User = Depends(staff_user)):
    """Enrol one student (or update an existing one). A pending account and an activation invitation are created; no password is ever shown or e-mailed."""
    if not can_manage_students(actor):
        raise HTTPException(403, "Adding students is not enabled for your account.")
    email, name = clean_email(body.email), proper_name(body.name)
    user = db.scalar(select(User).where(User.email == email))
    if user and user.role != "student":
        raise HTTPException(409, "This e-mail belongs to a staff account, not a student.")
    s = db.scalar(select(Student).where(Student.email == email))
    if s is not None:
        ensure_access(db, actor, s.student_id)  # a mentor may not touch a student outside their scope
    created = s is None
    cohort = _cohort_for(db, body.cohort, body.cohort_duration)
    chosen = _mentor_of(db, body.mentor_id) if (body.mentor_id and actor.role == "admin") else None
    if created:
        s = new_student(next_student_id(db), name, email, body.course.strip() or "Unassigned", cohort.name if cohort else "Unassigned")
        s.cohort_id = cohort.id if cohort else None
        s.mentor_id = actor.id if actor.role == "mentor" else None
        s.data_source = "MANUAL"
        db.add(s)
        db.flush()
        if chosen is not None:
            lifecycle.record_assignment(db, s, chosen.id, actor.id, "Chosen when the student was added")
            _tell_mentor(db, chosen, [s])
        elif actor.role == "mentor":
            lifecycle.record_assignment(db, s, actor.id, actor.id, "Added by the mentor")
        from . import notifications
        notifications.notify_covering_mentors(db, [s], skip_ids={chosen.id} if chosen is not None else ())
    else:
        s.name = name
        if body.course.strip():
            s.course = body.course.strip()
        if cohort:
            s.cohort, s.cohort_id = cohort.name, cohort.id
        if chosen is not None and lifecycle.record_assignment(db, s, chosen.id, actor.id, "Chosen in the enrolment form"):
            _tell_mentor(db, chosen, [s])
    db.flush()
    token = None
    if user is None:
        user = User(email=email, password_hash=_unusable_password(), full_name=name, role="student", student_id=s.student_id,
                    is_active=(s.status != "left"), account_status="pending", created_by=actor.id)
        db.add(user)
        db.flush()
        _, token = invitations.create_invitation(db, user, created_by=actor.id, wave=s.cohort if cohort else None)
    else:
        user.full_name = name
        user.student_id = user.student_id or s.student_id
    db.commit()
    audit.log(db, actor, "student_enrolled" if created else "student_updated", "student", s.student_id, {"email": email}, request.client.host if request.client else "")
    if token or chosen is not None:
        bg.add_task(deliver_in_background)
    msg = f"{'Enrolled' if created else 'Updated'} {s.name} ({s.student_id})."
    if token:
        msg += " An activation e-mail is on its way; the student chooses their own password."
    if chosen is not None:
        msg += f" {chosen.full_name} was told by e-mail that this student is theirs."
    if created:
        msg += " They appear in the dashboards after their first data import."
    return {"student_id": s.student_id, "name": s.name, "email": s.email, "created": created, "message": msg,
            "dev_activation_link": _dev_link(token) if token else None}


@router.post("/registry/{student_id}/resend-invitation")
@router.post("/registry/{student_id}/reset-password")  # legacy path: now sends a fresh invitation instead of a temporary password
def resend_invitation(student_id: str, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), actor: User = Depends(staff_user)):
    s = ensure_access(db, actor, student_id)
    user = _student_user(db, s)
    if not user:
        raise HTTPException(404, "This student has no sign-in account.")
    if s.status in ("left", "archived"):
        raise HTTPException(422, "This student is inactive or archived. Reinstate or restore them first.")
    if user.account_status == "active":  # forgotten password: block the old one until the new link is used
        user.password_hash = _unusable_password()
    _, token = invitations.create_invitation(db, user, created_by=actor.id)
    db.commit()
    audit.log(db, actor, "invitation_resent", "student", s.student_id, None, request.client.host if request.client else "")
    bg.add_task(deliver_in_background)
    return {"email": s.email, "message": f"A new activation e-mail was queued for {s.email}.", "dev_activation_link": _dev_link(token)}


@router.patch("/registry/{student_id}")
def edit_student(student_id: str, body: RegistryEdit, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), actor: User = Depends(staff_user)):
    """Correct a student's name, e-mail, course or cohort. A mentor needs the add-students permission and access to the student."""
    if not can_manage_students(actor):
        raise HTTPException(403, "Editing students is not enabled for your account.")
    s = ensure_access(db, actor, student_id)
    if s.status == "archived":
        raise HTTPException(409, "Restore this student before editing.")
    user = _student_user(db, s)
    token, changed = None, {}
    if body.name is not None and proper_name(body.name) != s.name:
        s.name = proper_name(body.name)
        changed["name"] = s.name
        if user:
            user.full_name = s.name
    if body.course is not None and body.course.strip() and body.course.strip() != s.course:
        s.course = body.course.strip()
        changed["course"] = s.course
    if body.email is not None and clean_email(body.email) != s.email:
        email = clean_email(body.email)
        if db.scalar(select(Student.student_id).where(Student.email == email, Student.student_id != s.student_id)) or \
           db.scalar(select(User.id).where(User.email == email, *([User.id != user.id] if user else []))):
            raise HTTPException(409, "This e-mail is already in use.")
        s.email = email
        changed["email"] = email
        if user:
            user.email = email
            if user.account_status != "active":   # the old address never got a usable link: send one to the corrected address
                _, token = invitations.create_invitation(db, user, created_by=actor.id)
    if body.cohort is not None and body.cohort.strip() != (s.cohort if s.cohort != "Unassigned" else ""):
        c = _cohort_for(db, body.cohort, body.cohort_duration)
        if c is not None and c.status == "archived":
            raise HTTPException(422, "Choose an existing, non-archived cohort.")
        s.cohort, s.cohort_id = (c.name, c.id) if c else ("Unassigned", None)
        changed["cohort"] = s.cohort
    notify_mentor = None
    if body.mentor_id is not None and actor.role == "admin":
        new_id = body.mentor_id or None
        mentor = _mentor_of(db, new_id) if new_id else None
        if lifecycle.record_assignment(db, s, new_id, actor.id, "Changed in the enrolment page"):
            changed["mentor"] = mentor.full_name if mentor else None
            if mentor is not None:
                _tell_mentor(db, mentor, [s])
                notify_mentor = mentor
    db.commit()
    audit.log(db, actor, "student_edited", "student", s.student_id, changed, request.client.host if request.client else "")
    if token or notify_mentor:
        bg.add_task(deliver_in_background)
    msg = f"Saved changes to {s.name}." if changed else "Nothing to change."
    if token:
        msg += f" A new activation e-mail was queued for {s.email}."
    return {"student_id": s.student_id, "message": msg, "dev_activation_link": _dev_link(token) if token else None}


class RegistryDelete(BaseModel):
    confirm_student_id: str = ""


@router.delete("/registry/{student_id}")
def delete_student(student_id: str, body: RegistryDelete, request: Request, db: Session = Depends(get_db), actor: User = Depends(staff_user)):
    """Permanently remove a student (and their sign-in). Admins: any student, after typing the student id.
    A mentor with the add-students permission may only remove a student they enrolled themselves who has no assessed data yet."""
    s = db.get(Student, student_id.strip().upper())
    if s is None:
        raise HTTPException(404, "Student not found")
    if body.confirm_student_id.strip().upper() != s.student_id:
        raise HTTPException(422, "Type the student ID to confirm the deletion.")
    if actor.role != "admin":
        user = _student_user(db, s)
        mine = bool(user and user.created_by == actor.id)
        if not (can_manage_students(actor) and mine and s.status == "new"):
            raise HTTPException(403, "You can only delete a student you enrolled yourself who has not been assessed yet. Ask an admin otherwise.")
    removed = lifecycle.delete_student_permanently(db, s)
    db.commit()
    audit.log(db, actor, "student_deleted_permanently", "student", student_id, {"removed_rows": removed}, request.client.host if request.client else "")
    return {"deleted": student_id, "message": f"Deleted {student_id} and everything stored about them."}


@router.post("/registry/{student_id}/leave")
def mark_left(student_id: str, body: LeaveIn, db: Session = Depends(get_db), admin: User = Depends(staff_user)):
    """Student quit the program: block sign-in and drop them from analytics. All history is kept."""
    s = ensure_access(db, admin, student_id)
    if s.status == "left":
        raise HTTPException(409, "This student is already marked as left.")
    s.status, s.left_at, s.left_reason = "left", datetime.utcnow(), body.reason.strip() or None
    user = _student_user(db, s)
    if user:
        user.is_active = False
    reason = f" Reason: {s.left_reason}." if s.left_reason else ""
    for iv in db.scalars(select(Intervention).where(Intervention.student_id == s.student_id, Intervention.status != "done")).all():
        iv.status, iv.note = "done", f"{iv.note} [Closed automatically: student left.{reason}]".strip()
    db.commit()
    return {"student_id": s.student_id, "status": s.status, "message": f"{s.name} is marked as left. Their history is kept and sign-in is disabled."}


@router.post("/registry/{student_id}/reinstate")
def reinstate(student_id: str, db: Session = Depends(get_db), actor: User = Depends(staff_user)):
    s = ensure_access(db, actor, student_id)
    if s.status != "left":
        raise HTTPException(409, "This student has not left.")
    s.status = "active" if db.get(Prediction, s.student_id) else "new"
    s.left_at = s.left_reason = None
    user = _student_user(db, s)
    if user:
        user.is_active = True
    db.commit()
    return {"student_id": s.student_id, "status": s.status, "message": f"{s.name} is back. Sign-in is enabled again."}


# ------------------------------------------------------------------ staff accounts (admins + mentors)
@router.get("/system-users")
def list_system_users(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    out = []
    for u in db.scalars(select(User).where(User.role.in_(("admin", "mentor"))).order_by(User.id)).all():
        inv = db.scalar(select(invitations.Invitation).where(invitations.Invitation.user_id == u.id).order_by(invitations.Invitation.id.desc()).limit(1))
        out.append({"id": u.id, "email": u.email, "name": u.full_name, "role": u.role, "can_import": bool(u.can_import),
                    "can_add_students": bool(u.can_add_students), "status": invitations.display_status(u, inv),
                    "employee_id": u.employee_id, "department": u.department,
                    "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None})
    return out


@router.post("/system-users")
def add_system_user(body: SystemUserIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), actor: User = Depends(admin_only)):
    email = clean_email(body.email)
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "A user with this e-mail already exists.")
    if body.role == "mentor" and not body.cohort_ids:
        raise HTTPException(422, "Choose the cohort this mentor will work with.")
    name = proper_name(body.name) if body.name.strip() else email.split("@")[0].replace(".", " ").replace("_", " ").title()
    u = User(email=email, password_hash=_unusable_password(), full_name=name, role=body.role, account_status="pending",
             can_import=body.role != "mentor", can_add_students=body.can_add_students, created_by=actor.id,
             employee_id=body.employee_id.strip() or None, department=body.department.strip() or None)
    db.add(u)
    db.flush()
    if body.role == "mentor" and body.courses:
        from .management import set_mentor_courses  # local import: avoids a module cycle
        set_mentor_courses(db, u.id, body.courses)
    if body.role == "mentor":
        from .management import set_mentor_cohorts
        set_mentor_cohorts(db, u.id, body.cohort_ids)
        from .management import tell_mentor_cohorts
        tell_mentor_cohorts(db, u, body.cohort_ids)
    _, token = invitations.create_invitation(db, u, created_by=actor.id)
    db.commit()
    audit.log(db, actor, "staff_invited", "user", u.id, {"email": email, "role": body.role}, request.client.host if request.client else "")
    bg.add_task(deliver_in_background)
    return {"id": u.id, "email": email, "role": body.role, "message": f"Invitation sent to {email}. They set their own password.",
            "dev_activation_link": _dev_link(token)}


class StaffPatch(BaseModel):
    can_import: Optional[bool] = None
    can_add_students: Optional[bool] = None
    is_active: Optional[bool] = None


@router.patch("/system-users/{uid}")
def patch_system_user(uid: int, body: StaffPatch, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_only)):
    u = db.get(User, uid)
    if not u or u.role == "student":
        raise HTTPException(404, "Staff user not found")
    if body.is_active is False:
        if u.id == actor.id:
            raise HTTPException(422, "You cannot deactivate your own account.")
        others = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active == True, User.id != u.id))  # noqa: E712
        if u.role == "admin" and not others:
            raise HTTPException(422, "At least one active admin must remain.")
    for k in ("can_add_students", "is_active"):   # can_import is deliberately not editable: mentors never import
        v = getattr(body, k)
        if v is not None:
            setattr(u, k, v)
    if body.is_active is not None:
        u.account_status = "deactivated" if not body.is_active else ("active" if u.last_login_at else "invited")
    db.commit()
    audit.log(db, actor, "staff_updated", "user", u.id, body.model_dump(exclude_none=True), request.client.host if request.client else "")
    return {"id": u.id, "message": "Updated."}


@router.post("/system-users/{uid}/resend-invitation")
def resend_staff_invitation(uid: int, bg: BackgroundTasks, db: Session = Depends(get_db), actor: User = Depends(admin_only)):
    u = db.get(User, uid)
    if not u or u.role == "student":
        raise HTTPException(404, "Staff user not found")
    _, token = invitations.create_invitation(db, u, created_by=actor.id)
    db.commit()
    bg.add_task(deliver_in_background)
    return {"message": f"A new invitation was queued for {u.email}.", "dev_activation_link": _dev_link(token)}


class StaffDelete(BaseModel):
    confirm_email: str = ""


@router.delete("/system-users/{uid}")
def delete_staff_user(uid: int, body: StaffDelete, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_only)):
    """Admin: permanently delete a mentor or another admin. Their students stay and become unassigned."""
    u = db.get(User, uid)
    if not u or u.role == "student":
        raise HTTPException(404, "Staff user not found")
    if u.id == actor.id:
        raise HTTPException(422, "You cannot delete your own account.")
    if body.confirm_email.strip().lower() != u.email.lower():
        raise HTTPException(422, "Type the e-mail address to confirm the deletion.")
    if u.role == "admin" and not db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active == True, User.id != u.id)):  # noqa: E712
        raise HTTPException(422, "At least one active admin must remain.")
    freed = lifecycle.delete_staff_user(db, u, actor.id)
    db.commit()
    audit.log(db, actor, "staff_deleted", "user", uid, {"role": u.role, "students_unassigned": freed}, request.client.host if request.client else "")
    return {"deleted": uid, "message": f"Deleted {u.full_name}." + (f" {freed} student(s) are now without a mentor." if freed else "")}


# ------------------------------------------------------------------ AI status (admin, read-only; keys stay in .env)
@router.get("/ai-status")
def ai_status(_: User = Depends(admin_only)):
    from ..ai.llm import overview
    return overview()


@router.post("/ai-test")
def ai_test(_: User = Depends(admin_only)):
    """One tiny real call per feature, so a wrong key, a stopped Ollama or a missing model shows up here and not in front of a student."""
    import time
    from ..ai.llm import feature_llm
    out = {}
    for f, c in feature_llm.items():
        if not c.available:
            out[f] = {"provider": c.provider, "ok": None, "note": "Rule-based: no model configured."}
            continue
        t0 = time.time()
        text = c.complete("Reply with the single word OK.", [{"role": "user", "content": "ping"}], max_tokens=10, temperature=0)
        out[f] = {"provider": c.provider, "model": c.model, "ok": bool(text), "seconds": round(time.time() - t0, 1),
                  "note": "Answered." if text else f"No answer, so rules are used. Reason: {c.last_error or 'empty reply'}"}
    return out
