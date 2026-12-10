"""Pure (dependency-free) access rule and audit scrubbing, so they can be unit-tested without a database."""

_SECRET_KEYS = {"password", "token", "password_hash", "new_password", "current_password"}


def scrub(detail):
    if not detail:
        return detail
    return {k: ("***" if k.lower() in _SECRET_KEYS else v) for k, v in detail.items()}


def allowed(user_role, user_id, user_student_id, user_cohort_ids, st_mentor_id, st_cohort_id, st_id, user_courses=(), st_course=None) -> bool:
    """Mentors see students assigned to them directly, or students of their course(s) in their cohort(s).

    A mentor with both courses and cohorts sees a student only when the course AND the cohort match; with only courses
    (older accounts) the course alone decides; with only cohorts the cohort alone decides."""
    if user_role == "admin":
        return True
    if user_role == "mentor":
        if st_mentor_id == user_id:
            return True
        in_course = st_course is not None and st_course in user_courses
        in_cohort = st_cohort_id is not None and st_cohort_id in user_cohort_ids
        if user_courses and user_cohort_ids:
            return in_course and in_cohort
        return in_course if user_courses else in_cohort
    return user_role == "student" and user_student_id is not None and user_student_id == st_id


LIFECYCLES = ("pending", "active", "inactive", "archived")
LABELS = {"pending": "Pending Activation", "active": "Active", "inactive": "Inactive", "archived": "Archived"}
PENDING_ACCOUNT = ("pending", "invited")


def lifecycle_of(status, account_status):
    """students.status is new | active | left | archived; the account decides Pending Activation vs Active."""
    if status == "archived":
        return "archived"
    if status == "left":
        return "inactive"
    return "pending" if account_status in PENDING_ACCOUNT else "active"
