"""Relational schema (MySQL 8 / SQLite). The same DDL is documented in /database/schema.sql."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

LongText = Text().with_variant(LONGTEXT(), "mysql")


class Student(Base):
    __tablename__ = "students"
    student_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    course: Mapped[str] = mapped_column(String(60), index=True)
    cohort: Mapped[str] = mapped_column(String(30), index=True)
    attendance_pct: Mapped[float] = mapped_column(Float)
    avg_assessment_score: Mapped[float] = mapped_column(Float)
    assignments_submitted_pct: Mapped[float] = mapped_column(Float)
    late_submissions: Mapped[int] = mapped_column(Integer)
    projects_completed: Mapped[int] = mapped_column(Integer)
    project_quality_score: Mapped[float] = mapped_column(Float)
    lms_logins_per_week: Mapped[float] = mapped_column(Float)
    lms_hours_per_week: Mapped[float] = mapped_column(Float)
    forum_posts: Mapped[int] = mapped_column(Integer)
    days_since_last_login: Mapped[int] = mapped_column(Integer)
    mock_interview_score: Mapped[float] = mapped_column(Float)
    resume_score: Mapped[float] = mapped_column(Float)
    certifications: Mapped[int] = mapped_column(Integer)
    weekly_activity: Mapped[list] = mapped_column(JSON)  # last 8 weekly LMS activity indices
    # lifecycle: new = enrolled, not yet assessed | active = has learning data | left = quit (history kept)
    status: Mapped[str] = mapped_column(String(12), default="active", index=True)
    registered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow, nullable=True)
    left_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    left_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # ---- common student schema (all nullable: NULL means "unknown", never zero) ----
    cohort_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cohorts.id", ondelete="SET NULL"), nullable=True, index=True)
    mentor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    data_source: Mapped[str] = mapped_column(String(24), default="MANUAL")  # SYNTHETIC_TRAINING | CSV_IMPORT | SIMULATED_LMS | REAL_LMS | MANUAL
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)
    average_marks: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    aptitude_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coding_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    communication_skill_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    assignments_completed: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # a count; the percentage is completed / assignments_total (NULL total = unknown %)
    assignments_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    login_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)      # logins in the last 30 days
    activity_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)   # learning events in the last 30 days
    last_activity_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    unknown_fields: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)     # legacy NOT NULL columns whose stored 0 means "unknown"
    # ---- archival (soft delete): status == "archived"; every record stays in the database ----
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    archived_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)       # users.id (no FK: survives user deletion)
    archive_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status_before_archive: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)

    skill_rows = relationship("StudentSkill", cascade="all, delete-orphan", lazy="selectin")
    prediction = relationship("Prediction", uselist=False, cascade="all, delete-orphan", lazy="selectin")


class StudentSkill(Base):
    __tablename__ = "student_skills"
    __table_args__ = (UniqueConstraint("student_id", "skill", name="uq_student_skill"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    skill: Mapped[str] = mapped_column(String(40))
    score: Mapped[float] = mapped_column(Float)


class Prediction(Base):
    """Cached ML output per student (refreshed by the seed / retrain scripts)."""
    __tablename__ = "predictions"
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), primary_key=True)
    predicted_score: Mapped[float] = mapped_column(Float)
    risk_prob: Mapped[float] = mapped_column(Float)
    risk_level: Mapped[str] = mapped_column(String(10), index=True)
    segment: Mapped[str] = mapped_column(String(40))
    readiness_score: Mapped[float] = mapped_column(Float)
    readiness_band: Mapped[str] = mapped_column(String(30))
    target_role: Mapped[str] = mapped_column(String(60))
    placement_prob: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(20))
    model_family: Mapped[str] = mapped_column(String(10), default="full")      # full = rich learning record, lean = common schema
    data_completeness: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class JobRole(Base):
    __tablename__ = "job_roles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    description: Mapped[str] = mapped_column(String(255))
    project: Mapped[str] = mapped_column(String(400))
    skills: Mapped[dict] = mapped_column(JSON)  # {skill: [required_level, weight]}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(160), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(10))  # admin | student
    student_id: Mapped[Optional[str]] = mapped_column(ForeignKey("students.student_id", ondelete="SET NULL"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)  # False = cannot sign in (student left)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    privacy_accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)   # when the person accepted the privacy notice
    privacy_version: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)           # which version of the notice
    account_status: Mapped[str] = mapped_column(String(12), default="active")  # pending | invited | active | deactivated (expired is derived)
    can_import: Mapped[bool] = mapped_column(Boolean, default=False)           # mentors: bulk import permission granted by an admin
    can_add_students: Mapped[bool] = mapped_column(Boolean, default=True)      # mentors: add individual students
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    employee_id: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)   # mentors / staff
    department: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


class Intervention(Base):
    """The 'Action' step of Data -> Analysis -> Prediction -> Recommendation -> Action."""
    __tablename__ = "interventions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(15), default="open", index=True)  # open | in_progress | done
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RecommendationLog(Base):
    __tablename__ = "recommendation_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MentorAssessment(Base):
    """Structured mentor reviews (project / interview / resume) that feed the student's metrics."""
    __tablename__ = "mentor_assessments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # project | interview | resume
    title: Mapped[str] = mapped_column(String(160), default="")
    ratings: Mapped[dict] = mapped_column(JSON)
    score: Mapped[float] = mapped_column(Float)
    comments: Mapped[str] = mapped_column(Text, default="")
    changes: Mapped[dict] = mapped_column(JSON)  # {field: {"from": x, "to": y}}
    assessor: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class JobMatchLog(Base):
    __tablename__ = "job_match_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    job_title: Mapped[str] = mapped_column(String(160), default="")
    score: Mapped[float] = mapped_column(Float)
    verdict: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SubscribedStudent(Base):
    """Enrolment registry: students added by name + e-mail from the admin 'Student registry' page."""
    __tablename__ = "subscribed_students"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UserActivity(Base):
    """One row per user per day they signed in; 'Active days' = number of rows."""
    __tablename__ = "user_activity"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_user_day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)


class Cohort(Base):
    __tablename__ = "cohorts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    duration_months: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 3 | 6 | null = custom dates
    status: Mapped[str] = mapped_column(String(10), default="active")  # active | completed | archived
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MentorAssignment(Base):
    """History of who mentored whom. The current mentor is `students.mentor_id`; every change adds a row here."""
    __tablename__ = "mentor_assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    mentor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    mentor_name: Mapped[str] = mapped_column(String(120), default="")   # snapshot, so history reads well after a mentor is removed
    assigned_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    unassigned_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    assigned_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(String(120), default="")


class CohortMentor(Base):
    __tablename__ = "cohort_mentors"
    __table_args__ = (UniqueConstraint("cohort_id", "mentor_id", name="uq_cohort_mentor"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cohort_id: Mapped[int] = mapped_column(ForeignKey("cohorts.id", ondelete="CASCADE"), index=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class MentorCourse(Base):
    """A mentor trains one or more COURSES and sees those students across every cohort (not tied to a cohort)."""
    __tablename__ = "mentor_courses"
    __table_args__ = (UniqueConstraint("mentor_id", "course", name="uq_mentor_course"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course: Mapped[str] = mapped_column(String(60), index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)  # no FK: logs outlive users
    actor_name: Mapped[str] = mapped_column(String(120), default="")
    actor_role: Mapped[str] = mapped_column(String(10), default="")
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[str] = mapped_column(String(30), default="")
    target_id: Mapped[str] = mapped_column(String(40), default="")
    detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    ip: Mapped[str] = mapped_column(String(45), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class Invitation(Base):
    """Single-use activation link. Only the SHA-256 hash of the token is stored."""
    __tablename__ = "invitations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | used | revoked
    wave: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Notification(Base):
    """In-app notice shown under the bell (for example: a student was assigned to a mentor)."""
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(30), default="info")
    text: Mapped[str] = mapped_column(String(300))
    link: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class EmailOutbox(Base):
    __tablename__ = "email_outbox"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    to_email: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="invitation")
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)  # pending | sent | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    invitation_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class ImportJob(Base):
    __tablename__ = "import_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20), default="csv")
    filename: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(12), default="preview")  # preview | validated | processing | done | failed
    source: Mapped[str] = mapped_column(String(24), default="CSV_IMPORT")
    csv_text: Mapped[Optional[str]] = mapped_column(LongText, nullable=True)
    mapping: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    options: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    created_by_name: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class SyncRun(Base):
    __tablename__ = "sync_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    connector: Mapped[str] = mapped_column(String(30))
    mode: Mapped[str] = mapped_column(String(12), default="simulation")
    status: Mapped[str] = mapped_column(String(12), default="running")  # running | done | failed
    fetched: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    triggered_by: Mapped[str] = mapped_column(String(120), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class MentorNote(Base):
    """Internal mentoring notes and follow-ups. Never shown to students."""
    __tablename__ = "mentor_notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    author_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    author_name: Mapped[str] = mapped_column(String(120), default="")
    note: Mapped[str] = mapped_column(Text)
    follow_up_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | done
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MentorFollowUp(Base):
    """An admin asks a mentor to follow up on a student by a date. Never shown to students."""
    __tablename__ = "mentor_followups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    mentor_id: Mapped[int] = mapped_column(Integer, index=True)        # users.id (no FK: history survives a removed mentor)
    note: Mapped[str] = mapped_column(Text)
    due_on: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(10), default="open", index=True)   # open | done
    created_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completion_note: Mapped[str] = mapped_column(Text, default="")


class StudentFeedback(Base):
    """A message a mentor or admin sends to a student. Unlike MentorNote, students can read these."""
    __tablename__ = "student_feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    author_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    author_name: Mapped[str] = mapped_column(String(120), default="")
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AssessmentResult(Base):
    """Assessment history (time series). Source tells whether it is synthetic, imported or from an LMS."""
    __tablename__ = "assessment_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20), default="quiz")  # quiz | test | assignment | mock | project
    taken_on: Mapped[date] = mapped_column(Date, index=True)
    score: Mapped[float] = mapped_column(Float)
    max_score: Mapped[float] = mapped_column(Float, default=100)
    source: Mapped[str] = mapped_column(String(24), default="MANUAL")


class WeeklyMetric(Base):
    """Weekly attendance / engagement snapshot (time series)."""
    __tablename__ = "weekly_metrics"
    __table_args__ = (UniqueConstraint("student_id", "week_start", name="uq_student_week"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id", ondelete="CASCADE"), index=True)
    week_start: Mapped[date] = mapped_column(Date, index=True)
    attendance_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    submissions_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)   # project / assignment submission rate for the week
    logins: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    activity_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(24), default="MANUAL")
