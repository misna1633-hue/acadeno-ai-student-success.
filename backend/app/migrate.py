"""Lightweight, idempotent upgrades for databases created by an older version of the app.

`create_all` only creates missing tables, so new columns are added here, and the first-admin bootstrap lives here too.
"""
import logging
from datetime import datetime

from sqlalchemy import inspect, select, text

from .config import settings
from .models import Student, User
from .security import hash_password

log = logging.getLogger("migrate")

ADDITIONS = [  # (table, column, DDL type) - all valid on SQLite and MySQL
    ("users", "is_active", "BOOLEAN NOT NULL DEFAULT 1"),
    ("users", "must_change_password", "BOOLEAN NOT NULL DEFAULT 0"),
    ("users", "privacy_accepted_at", "DATETIME NULL"),
    ("users", "privacy_version", "VARCHAR(20) NULL"),
    ("students", "status", "VARCHAR(12) NOT NULL DEFAULT 'active'"),
    ("students", "registered_at", "DATETIME NULL"),
    ("students", "left_at", "DATETIME NULL"),
    ("students", "left_reason", "VARCHAR(255) NULL"),
    # --- enterprise upgrade: common nullable student schema ---
    ("students", "cohort_id", "INTEGER NULL"),
    ("students", "mentor_id", "INTEGER NULL"),
    ("students", "data_source", "VARCHAR(24) NOT NULL DEFAULT 'MANUAL'"),
    ("students", "updated_at", "DATETIME NULL"),
    ("students", "average_marks", "FLOAT NULL"),
    ("students", "aptitude_score", "FLOAT NULL"),
    ("students", "coding_score", "FLOAT NULL"),
    ("students", "communication_skill_score", "FLOAT NULL"),
    ("students", "assignments_completed", "FLOAT NULL"),
    ("students", "assignments_total", "INTEGER NULL"),
    ("students", "login_count", "INTEGER NULL"),
    ("students", "activity_count", "INTEGER NULL"),
    ("students", "last_activity_at", "DATETIME NULL"),
    ("students", "unknown_fields", "JSON NULL"),
    ("users", "account_status", "VARCHAR(12) NOT NULL DEFAULT 'active'"),
    ("users", "can_import", "BOOLEAN NOT NULL DEFAULT 0"),
    ("users", "can_add_students", "BOOLEAN NOT NULL DEFAULT 1"),
    ("users", "last_login_at", "DATETIME NULL"),
    ("users", "created_by", "INTEGER NULL"),
    ("users", "employee_id", "VARCHAR(30) NULL"),
    ("users", "department", "VARCHAR(80) NULL"),
    ("students", "archived_at", "DATETIME NULL"),
    ("students", "archived_by", "INTEGER NULL"),
    ("students", "archive_reason", "VARCHAR(255) NULL"),
    ("students", "status_before_archive", "VARCHAR(12) NULL"),
    ("cohorts", "description", "VARCHAR(255) NULL"),
    ("cohorts", "duration_months", "INTEGER NULL"),
    ("cohorts", "completed_at", "DATETIME NULL"),
    ("cohorts", "archived_at", "DATETIME NULL"),
    ("predictions", "model_family", "VARCHAR(10) NOT NULL DEFAULT 'full'"),
    ("predictions", "data_completeness", "FLOAT NULL"),
    ("weekly_metrics", "submissions_pct", "FLOAT NULL"),
]

LEGACY_METRICS = ["attendance_pct", "avg_assessment_score", "assignments_submitted_pct", "project_quality_score",
                  "lms_logins_per_week", "lms_hours_per_week", "mock_interview_score", "resume_score"]


def derive_common_fields(st, skills: dict) -> dict:
    """Project the rich legacy record onto the common schema (used only for the synthetic seed cohort).

    These are documented proxies, not measurements: coding = mean(python, DSA), aptitude = mean(statistics, DSA),
    communication = communication skill. Missing skills stay None.
    """
    def mean(*keys):
        vals = [skills[k] for k in keys if skills.get(k) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    wa = st.weekly_activity or []
    return {
        "average_marks": round(st.avg_assessment_score, 1),
        "coding_score": mean("python", "dsa_problem_solving"),
        "aptitude_score": mean("statistics", "dsa_problem_solving"),
        "communication_skill_score": mean("communication"),
        "assignments_completed": round(st.assignments_submitted_pct, 1),
        "assignments_total": 100,  # synthetic records only have a percentage, i.e. "x out of 100"
        "login_count": int(round(st.lms_logins_per_week * 4.3)),
        "activity_count": int(round(sum(wa[-4:]))) if wa else None,
    }


def run_migrations(engine):
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, col, ddl in ADDITIONS:
            if insp.has_table(table) and col not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
                log.info("added %s.%s", table, col)
        if insp.has_table("students"):
            conn.execute(text("UPDATE students SET registered_at = :now WHERE registered_at IS NULL"), {"now": datetime.utcnow()})
            conn.execute(text("UPDATE students SET updated_at = :now WHERE updated_at IS NULL"), {"now": datetime.utcnow()})


COHORT_RENAMES = {"Jan-2026": "Jan Cohort", "Apr-2026": "Apr Cohort", "Jul-2026": "July Cohort"}


def backfill_common_schema(db):
    """Idempotent: cohorts from the free-text column, provenance, unknown-field tracking, common fields for seed rows."""
    from .models import Cohort, StudentSkill  # local: avoid import cycle at module load

    for c in db.scalars(select(Cohort)):          # standard display names (old databases keep working)
        if c.name in COHORT_RENAMES and COHORT_RENAMES[c.name] not in {x.name for x in db.scalars(select(Cohort))}:
            c.name = COHORT_RENAMES[c.name]
    db.flush()
    names = {c.name: c for c in db.scalars(select(Cohort))}
    for st in db.scalars(select(Student)):
        st.cohort = COHORT_RENAMES.get(st.cohort, st.cohort)
        if st.cohort and st.cohort != "Unassigned" and st.cohort_id is None:
            c = names.get(st.cohort)
            if c is None:
                c = Cohort(name=st.cohort)
                db.add(c)
                db.flush()
                names[st.cohort] = c
            st.cohort_id = c.id
        if st.status == "new":
            if st.unknown_fields is None:
                st.unknown_fields = list(LEGACY_METRICS)
            continue
        # Only rows from the built-in generator (demo e-mail domain) are labelled synthetic; anything else
        # created before provenance existed stays MANUAL rather than being mislabelled.
        if (st.data_source in (None, "", "MANUAL") and st.average_marks is None and st.unknown_fields is None
                and (st.email or "").endswith("@acadeno.demo")):
            sk = {r.skill: r.score for r in db.scalars(select(StudentSkill).where(StudentSkill.student_id == st.student_id))}
            for k, v in derive_common_fields(st, sk).items():
                setattr(st, k, v)
            st.data_source = "SYNTHETIC_TRAINING"
    from .lifecycle import backfill_assignment_history
    backfill_assignment_history(db)
    _backfill_mentor_courses(db)
    from . import cohort_duration
    for c in db.scalars(select(Cohort)):      # May/Sep = 3 months, Jul = 6 months (Jan is chosen by the admin); never overwrites a chosen duration
        if c.duration_months is None and cohort_duration.suggest(c.name):
            cohort_duration.apply(c, None, cohort_duration.suggest(c.name), None)
    db.commit()


def _backfill_mentor_courses(db):
    """Databases from before course-based mentoring: derive each mentor's courses from the cohorts they used to mentor."""
    from .models import CohortMentor, MentorCourse
    if db.scalar(select(MentorCourse.id).limit(1)):
        return
    for cm in db.scalars(select(CohortMentor)).all():
        for course in set(db.scalars(select(Student.course).where(Student.cohort_id == cm.cohort_id)).all()):
            if course and course != "Unassigned" and not db.scalar(select(MentorCourse.id).where(MentorCourse.mentor_id == cm.mentor_id, MentorCourse.course == course)):
                db.add(MentorCourse(mentor_id=cm.mentor_id, course=course))
    db.flush()


def migrate_legacy_registry(db, engine):
    """Earlier versions kept registry students in `subscribed_students`; move them into `students` (status = new)."""
    if not inspect(engine).has_table("subscribed_students"):
        return 0
    from .services import next_student_id  # local import: avoids a cycle

    rows = db.execute(text("SELECT name, email, registered_at FROM subscribed_students")).all()
    moved = 0
    for name, email, reg in rows:
        if db.scalar(select(Student.student_id).where(Student.email == email)):
            continue
        if isinstance(reg, str):
            try:
                reg = datetime.fromisoformat(reg)
            except ValueError:
                reg = datetime.utcnow()
        sid = next_student_id(db)
        db.add(new_student(sid, name, email, "Unassigned", "Unassigned", reg or datetime.utcnow()))
        db.flush()
        user = db.scalar(select(User).where(User.email == email, User.role == "student"))
        if user and not user.student_id:
            user.student_id = sid
        moved += 1
    db.commit()
    if moved:
        log.info("moved %d registry students into the main student table", moved)
    return moved


def new_student(student_id, name, email, course="Unassigned", cohort="Unassigned", registered=None) -> Student:
    """An enrolled student with no learning data yet (status 'new'; excluded from analytics until assessed)."""
    return Student(student_id=student_id, name=name, email=email, course=course, cohort=cohort, status="new",
                   registered_at=registered or datetime.utcnow(), weekly_activity=[0.0] * 8,
                   attendance_pct=0, avg_assessment_score=0, assignments_submitted_pct=0, late_submissions=0,
                   projects_completed=0, project_quality_score=0, lms_logins_per_week=0, lms_hours_per_week=0,
                   forum_posts=0, days_since_last_login=0, mock_interview_score=0, resume_score=0, certifications=0)


def ensure_bootstrap_admin(db):
    """If ADMIN_EMAIL + ADMIN_PASSWORD are set and no admin exists yet, create the first admin."""
    if not (settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD):
        return
    if db.scalar(select(User.id).where(User.role == "admin").limit(1)):
        return
    db.add(User(email=settings.ADMIN_EMAIL, password_hash=hash_password(settings.ADMIN_PASSWORD),
                full_name=settings.ADMIN_NAME, role="admin"))
    db.commit()
    log.info("created first admin %s from environment variables", settings.ADMIN_EMAIL)


def ensure_job_roles(db):
    """The job-role catalogue (skills each role needs) is reference data, not student data: make sure it exists on a brand-new database."""
    from .ml.catalog import ROLES
    from .models import JobRole
    if db.scalar(select(JobRole.id).limit(1)) is not None:
        return
    for name, r in ROLES.items():
        db.add(JobRole(name=name, description=r["description"], project=r["project"], skills={k: list(v) for k, v in r["skills"].items()}))
    db.commit()
    log.info("loaded %d job roles", len(ROLES))
