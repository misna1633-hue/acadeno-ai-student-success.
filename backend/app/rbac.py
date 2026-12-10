"""Role-based access control. Every rule is enforced here on the server; the frontend only hides links.

admin  : everything
mentor : students assigned directly (students.mentor_id) or on a course they train (mentor_courses), in any cohort
student: only their own record
"""
from fastapi import Depends, HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .access_rules import allowed
from .db import get_db
from .models import CohortMentor, MentorCourse, Student, User
from .security import current_user

STAFF = ("admin", "mentor")


def staff_user(user: User = Depends(current_user)) -> User:
    if user.role not in STAFF:
        raise HTTPException(403, "Staff access required")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user


def importer(user: User = Depends(admin_user)) -> User:
    """Every kind of data import is admin-only. Mentors can never import, whatever their stored `can_import` flag says."""
    return user


def mentor_cohort_ids(db: Session, user: User) -> list:
    return list(db.scalars(select(CohortMentor.cohort_id).where(CohortMentor.mentor_id == user.id)))


def mentor_courses(db: Session, user: User) -> list:
    return list(db.scalars(select(MentorCourse.course).where(MentorCourse.mentor_id == user.id)))


def scope_condition(db: Session, user: User):
    """SQLAlchemy condition limiting `Student` rows to what `user` may see (None = no restriction)."""
    if user.role == "admin":
        return None
    if user.role == "mentor":
        courses, cohorts = mentor_courses(db, user), mentor_cohort_ids(db, user)
        conds = [Student.mentor_id == user.id]
        if courses and cohorts:
            conds.append(and_(Student.course.in_(courses), Student.cohort_id.in_(cohorts)))   # their courses within their cohorts
        elif courses:
            conds.append(Student.course.in_(courses))   # older accounts: course-based, any cohort
        elif cohorts:
            conds.append(Student.cohort_id.in_(cohorts))
        return and_(Student.status != "archived", or_(*conds))  # archived students are admin-only
    return Student.student_id == (user.student_id or "")


def scoped_students(db: Session, user: User):
    q = select(Student)
    cond = scope_condition(db, user)
    return q if cond is None else q.where(cond)


def ensure_access(db: Session, user: User, student_id: str) -> Student:
    st = db.get(Student, student_id)
    courses = mentor_courses(db, user) if user.role == "mentor" else []
    cohorts = mentor_cohort_ids(db, user) if user.role == "mentor" else []
    if st is not None and st.status == "archived" and user.role != "admin":
        st = None  # archived records are visible to admins only
    # same 404 for "missing" and "not yours" so ids cannot be probed
    if st is None or not allowed(user.role, user.id, user.student_id, cohorts, st.mentor_id, st.cohort_id, st.student_id, courses, st.course):
        raise HTTPException(404 if user.role == "mentor" else 403 if st else 404,
                            "Student not found" if user.role == "mentor" else "You can only view your own profile")
    return st


def can_manage_students(user: User) -> bool:
    return user.role == "admin" or (user.role == "mentor" and user.can_add_students)
