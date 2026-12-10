"""Admin -> mentor follow-ups: an admin asks a mentor to follow up on a student by a date.

The mentor sees them on their dashboard and marks them done (with an optional reply). Done items stay as history.
Students never see any of this: there is no student-facing route.
"""
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..models import MentorFollowUp, Student, User
from ..rbac import admin_user, ensure_access, staff_user

router = APIRouter(prefix="/api/mentor-followups", tags=["mentor-followups"])


class FollowUpIn(BaseModel):
    student_id: str = Field(min_length=1, max_length=16)
    mentor_id: int
    note: str = Field(min_length=1, max_length=1000)
    due_on: date


class FollowUpPatch(BaseModel):
    note: Optional[str] = Field(None, min_length=1, max_length=1000)
    due_on: Optional[date] = None
    status: Optional[str] = Field(None, pattern="^done$")
    completion_note: Optional[str] = Field(None, max_length=500)


def _out(f: MentorFollowUp, student_name: str, mentor_name: str) -> dict:
    return {"id": f.id, "student_id": f.student_id, "student_name": student_name or f.student_id, "mentor_id": f.mentor_id,
            "mentor_name": mentor_name or "Removed mentor", "note": f.note, "due_on": f.due_on.isoformat(), "status": f.status,
            "overdue": f.status == "open" and f.due_on < date.today(), "assigned_by": f.created_by_name,
            "created_at": f.created_at.isoformat(timespec="minutes"),
            "completed_at": f.completed_at.isoformat(timespec="minutes") if f.completed_at else None, "completion_note": f.completion_note}


def _one(db: Session, f: MentorFollowUp) -> dict:
    st = db.get(Student, f.student_id)
    m = db.get(User, f.mentor_id)
    return _out(f, st.name if st else "", m.full_name if m else "")


@router.get("")
def list_followups(mentor_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    """A mentor gets their own; an admin gets everyone's (optionally for one mentor). Open: soonest first. Done: latest first."""
    q = (select(MentorFollowUp, Student.name, User.full_name)
         .join(Student, Student.student_id == MentorFollowUp.student_id)
         .outerjoin(User, User.id == MentorFollowUp.mentor_id))
    if user.role == "mentor":
        q = q.where(MentorFollowUp.mentor_id == user.id)
    elif mentor_id:
        q = q.where(MentorFollowUp.mentor_id == mentor_id)
    rows = [_out(f, sn, mn) for f, sn, mn in db.execute(q).all()]
    open_ = sorted((r for r in rows if r["status"] == "open"), key=lambda r: (r["due_on"], r["id"]))
    done = sorted((r for r in rows if r["status"] == "done"), key=lambda r: r["completed_at"] or "", reverse=True)[:200]
    return {"open": open_, "done": done}


@router.get("/mentors")
def mentors_for_student(student_id: str, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    """Active mentors who can see this student, the assigned one first. Used by the admin form."""
    st = db.get(Student, student_id)
    if st is None:
        raise HTTPException(404, "Student not found")
    out = []
    for m in db.scalars(select(User).where(User.role == "mentor", User.is_active == True).order_by(User.full_name)).all():  # noqa: E712
        try:
            ensure_access(db, m, student_id)
        except HTTPException:
            continue
        out.append({"id": m.id, "name": m.full_name, "assigned": st.mentor_id == m.id})
    out.sort(key=lambda m: (not m["assigned"], m["name"]))
    return out


@router.post("")
def create_followup(body: FollowUpIn, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    sid = body.student_id.strip()
    st = db.get(Student, sid)
    if st is None or st.status == "archived":
        raise HTTPException(404, "Student not found")
    mentor = db.get(User, body.mentor_id)
    if mentor is None or mentor.role != "mentor" or not mentor.is_active:
        raise HTTPException(422, "Choose an active mentor.")
    try:
        ensure_access(db, mentor, sid)
    except HTTPException:
        raise HTTPException(422, "That mentor does not have access to this student.")
    f = MentorFollowUp(student_id=sid, mentor_id=mentor.id, note=body.note.strip(), due_on=body.due_on, created_by=actor.id, created_by_name=actor.full_name)
    db.add(f)
    from . import notifications
    notifications.add(db, mentor.id, f"New follow-up from the admin: {st.name} ({sid}), due {body.due_on.isoformat()}", f"/mentor?student={sid}", "followup")
    db.commit()
    audit.log(db, actor, "mentor_followup_created", "student", sid, {"mentor_id": mentor.id, "due_on": body.due_on.isoformat()})
    return _one(db, f)


@router.patch("/{fid}")
def update_followup(fid: int, body: FollowUpPatch, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    f = db.get(MentorFollowUp, fid)
    if f is None or (user.role == "mentor" and f.mentor_id != user.id):
        raise HTTPException(404, "Follow-up not found")
    if user.role == "mentor":
        if body.note is not None or body.due_on is not None:
            raise HTTPException(403, "Only an admin can change what was asked or its date.")
        if body.status != "done":
            raise HTTPException(422, "Mark the follow-up as done.")
        if f.status == "done":
            raise HTTPException(409, "This follow-up is already done.")
        f.status, f.completed_at, f.completion_note = "done", datetime.utcnow(), (body.completion_note or "").strip()
    else:
        if f.status == "done":
            raise HTTPException(409, "Completed follow-ups are kept as history and cannot be edited.")
        if body.status:
            raise HTTPException(403, "Only the mentor marks a follow-up as done.")
        if body.note is not None:
            f.note = body.note.strip()
        if body.due_on is not None:
            f.due_on = body.due_on
    db.commit()
    audit.log(db, user, "mentor_followup_updated", "student", f.student_id, {"id": f.id, "status": f.status})
    return _one(db, f)


@router.delete("/{fid}")
def delete_followup(fid: int, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    f = db.get(MentorFollowUp, fid)
    if f is None:
        raise HTTPException(404, "Follow-up not found")
    if f.status == "done":
        raise HTTPException(409, "Completed follow-ups are kept as history and cannot be deleted.")
    sid = f.student_id
    db.delete(f)
    db.commit()
    audit.log(db, actor, "mentor_followup_deleted", "student", sid, {"id": fid})
    return {"deleted": fid}
