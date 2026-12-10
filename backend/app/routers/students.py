from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import doc_text, services
from ..ai import assistant, jobmatch_ai, recommender
from ..ai.llm import feature_llm, llm
from ..db import get_db
from ..deps import get_predictor
from ..ml import career, jobmatch
from ..models import ChatMessage, Cohort, JobMatchLog, MentorAssessment, MentorCourse, RecommendationLog, Student, StudentFeedback, User
from ..ml.engine import lean_input, uses_lean
from ..ml import lean as lean_engine
from ..profile import redact_for_student
from ..rbac import ensure_access
from ..rbac import staff_user
from ..security import current_user

router = APIRouter(prefix="/api", tags=["students"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    target_role: Optional[str] = None


class WhatIfIn(BaseModel):
    changes: Dict[str, float]
    target_role: Optional[str] = None


class RoleIn(BaseModel):
    target_role: Optional[str] = None


NOT_ASSESSED = "This student has not been assessed yet. Scores and recommendations appear after their first data import."


def _profile(db, predictor, student_id, role=None, explain=True):
    st = db.get(Student, student_id)
    if st is not None and st.status == "new":
        raise HTTPException(409, NOT_ASSESSED)
    if st is not None and uses_lean(st):
        raise HTTPException(409, "This feature needs the full learning record. Imported (common-schema) students have scores, skill gaps and readiness only.")
    p = services.profile_for(db, predictor, student_id, role, explain)
    if p is None:
        raise HTTPException(404, "Student not found")
    return p


@router.get("/roles")
def roles(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [{"name": n, "description": r["description"], "project": r["project"],
             "skills": [{"skill": k, "required": v[0], "weight": v[1]} for k, v in r["skills"].items()]}
            for n, r in services.roles_dict(db).items()]


def cohort_info(db, st) -> Optional[dict]:
    """The student's cohort with its length, so every page can show the duration and the end date."""
    if st is None:
        return None
    c = db.get(Cohort, st.cohort_id) if st.cohort_id else (db.scalar(select(Cohort).where(Cohort.name == st.cohort)) if st.cohort else None)
    if c is None:
        return None
    return {"name": c.name, "duration_months": c.duration_months, "status": c.status,
            "start_date": c.start_date.isoformat() if c.start_date else None, "end_date": c.end_date.isoformat() if c.end_date else None}


def lean_profile(db, st, user):
    """Profile for students on the common schema. Students never receive the risk estimate or its factors."""
    li = lean_input(st)
    risk, ready = lean_engine.risk(li), lean_engine.readiness(li)
    out = {"profile_type": "common_schema", "status": st.status, "data_source": st.data_source,
           "student": {"student_id": st.student_id, "name": st.name, "course": st.course, "cohort": st.cohort},
           "skills": lean_engine.skill_gaps(li), "readiness": ready, "engagement": lean_engine.engagement(li),
           "known": {k: v for k, v in li.items() if v is not None}, "model_version": lean_engine.VERSION}
    from ..models import WeeklyMetric
    wm = db.scalars(select(WeeklyMetric).where(WeeklyMetric.student_id == st.student_id, WeeklyMetric.activity_count.isnot(None)).order_by(WeeklyMetric.week_start)).all()
    if wm:
        out["weekly_activity"] = [float(w.activity_count) for w in wm]
    unknown = set(st.unknown_fields or [])
    out["student"].update({k: (None if k in unknown else getattr(st, k, None)) for k in ("project_quality_score", "mock_interview_score", "resume_score", "projects_completed", "late_submissions")})
    if st.assignments_total:
        out["student"]["assignments_submitted_pct"] = round(min(100, (st.assignments_completed or 0) / st.assignments_total * 100))
    if user.role == "student":
        out["focus_areas"] = [g["skill"] for g in out["skills"] if g["status"] == "below benchmark"][:3]
        return out
    out["risk"] = risk
    return out


@router.get("/students/{student_id}/profile")
def profile(student_id: str, role: Optional[str] = None, db: Session = Depends(get_db),
            predictor=Depends(get_predictor), user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    st = db.get(Student, student_id)
    if st is not None and st.status == "new":
        return {"not_assessed": True, "cohort_info": cohort_info(db, st), "student": {k: getattr(st, k) for k in (
            "student_id", "name", "course", "cohort", "project_quality_score", "mock_interview_score", "resume_score")}}
    if st is not None and uses_lean(st):
        return {**lean_profile(db, st, user), "cohort_info": cohort_info(db, st)}
    p = _profile(db, predictor, student_id, role)
    p["cohort_info"] = cohort_info(db, st)
    p["status"] = st.status
    p["left_at"] = st.left_at.date().isoformat() if st.left_at else None
    p["left_reason"] = st.left_reason
    return redact_for_student(p) if user.role == "student" else p


@router.get("/students/{student_id}/recommendations")
def latest_recommendations(student_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    log = db.scalar(select(RecommendationLog).where(RecommendationLog.student_id == student_id)
                    .order_by(RecommendationLog.created_at.desc()).limit(1))
    return {**log.payload, "created_at": log.created_at.isoformat(timespec="minutes")} if log else None


@router.post("/students/{student_id}/recommendations")
def generate_recommendations(student_id: str, body: RoleIn, db: Session = Depends(get_db),
                             predictor=Depends(get_predictor), user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    prof = _profile(db, predictor, student_id, body.target_role)
    out = recommender.generate(prof, feature_llm["recommendations"])
    out["target_role"] = prof["target_role"]
    log = RecommendationLog(student_id=student_id, source=out["source"], payload=out)
    db.add(log); db.commit()
    return {**out, "created_at": log.created_at.isoformat(timespec="minutes")}


@router.post("/students/{student_id}/what-if")
def what_if(student_id: str, body: WhatIfIn, db: Session = Depends(get_db), predictor=Depends(get_predictor),
            user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    prof = _profile(db, predictor, student_id, body.target_role, explain=False)
    row = {**prof["student"], **{f"skill_{k}": v for k, v in prof["skills"].items()}}
    res = predictor.what_if(row, body.changes)
    roles = services.roles_dict(db)
    r_before = prof["readiness"]
    r_after = career.readiness_score(res["applied"], prof["skills"], roles, prof["target_role"])
    return {"before": res["before"], "after": res["after"], "delta_score": res["delta_score"],
            "delta_risk": res["delta_risk"],
            "readiness_before": r_before["score"], "readiness_after": r_after["score"],
            "readiness_band_after": r_after["band"]}


@router.post("/students/{student_id}/assistant")
def ask_assistant(student_id: str, body: ChatIn, db: Session = Depends(get_db), predictor=Depends(get_predictor),
                  user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    prof = _profile(db, predictor, student_id, body.target_role)
    hist = db.scalars(select(ChatMessage).where(ChatMessage.student_id == student_id)
                      .order_by(ChatMessage.id.desc()).limit(8)).all()[::-1]
    history = [{"role": m.role, "content": m.content} for m in hist]
    out = assistant.answer(body.message, prof, history, feature_llm["assistant"])
    db.add_all([ChatMessage(student_id=student_id, role="user", content=body.message),
                ChatMessage(student_id=student_id, role="assistant", content=out["answer"])])
    db.commit()
    return out


@router.get("/students/{student_id}/chat")
def chat_history(student_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    msgs = db.scalars(select(ChatMessage).where(ChatMessage.student_id == student_id)
                      .order_by(ChatMessage.id.desc()).limit(30)).all()[::-1]
    return {"messages": [{"role": m.role, "content": m.content} for m in msgs], "suggestions": assistant.SUGGESTIONS,
            "llm_enabled": feature_llm["assistant"].available, "ai_provider": feature_llm["assistant"].provider}


# ------------------------------------------------------------------ mentor feedback + job match
@router.get("/students/{student_id}/assessments")
def my_assessments(student_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    rows = db.scalars(select(MentorAssessment).where(MentorAssessment.student_id == student_id)
                      .order_by(MentorAssessment.id.desc()).limit(50)).all()
    return [{"id": a.id, "kind": a.kind, "title": a.title, "score": a.score, "comments": a.comments, "assessor": a.assessor,
             "created_at": a.created_at.isoformat(timespec="minutes")} for a in rows]


class FeedbackIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)


def _feedback_out(f: StudentFeedback) -> dict:
    return {"id": f.id, "author": f.author_name, "message": f.message, "created_at": f.created_at.isoformat(timespec="minutes")}


def _mentor_names(db: Session, st: Student) -> list:
    """Who mentors this student: the directly assigned mentor, otherwise the mentors of the student's course."""
    if st.mentor_id:
        m = db.get(User, st.mentor_id)
        return [m.full_name] if m and m.is_active else []
    from ..models import CohortMentor
    # same rule as access_rules.allowed: course AND cohort when a mentor has both; cohort-only mentors cover their cohort; older course-only mentors cover the course
    courses, cohorts = {}, {}
    for mid, c in db.execute(select(MentorCourse.mentor_id, MentorCourse.course)).all():
        courses.setdefault(mid, set()).add(c)
    for mid, c in db.execute(select(CohortMentor.mentor_id, CohortMentor.cohort_id)).all():
        cohorts.setdefault(mid, set()).add(c)
    ids = []
    for mid in set(courses) | set(cohorts):
        in_course = st.course in courses.get(mid, set())
        in_cohort = st.cohort_id is not None and st.cohort_id in cohorts.get(mid, set())
        ok = (in_course and in_cohort) if (mid in courses and mid in cohorts) else (in_course if mid in courses else in_cohort)
        if ok:
            ids.append(mid)
    users = [db.get(User, i) for i in ids]
    return sorted(u.full_name for u in users if u and u.is_active)


@router.get("/students/{student_id}/feedback")
def list_feedback(student_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Messages from mentors. A student reads their own; staff read the students they can access."""
    st = ensure_access(db, user, student_id)
    rows = db.scalars(select(StudentFeedback).where(StudentFeedback.student_id == student_id)
                      .order_by(StudentFeedback.id.desc()).limit(200)).all()
    return {"mentors": _mentor_names(db, st), "messages": [_feedback_out(f) for f in rows]}


@router.post("/students/{student_id}/feedback")
def send_feedback(student_id: str, body: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    if user.role != "mentor":
        raise HTTPException(403, "Only a student's mentor can send feedback to a student.")  # no admin-to-student messaging
    ensure_access(db, user, student_id)
    f = StudentFeedback(student_id=student_id, author_id=user.id, author_name=user.full_name, message=body.message.strip())
    db.add(f)
    db.commit()
    return _feedback_out(f)


class JobMatchIn(BaseModel):
    job_title: str = Field("", max_length=160)
    job_description: str = Field(max_length=20000)
    resume_text: str = Field(max_length=20000)


class ExtractIn(BaseModel):
    filename: str = Field(max_length=200)
    content_base64: str = Field(max_length=8_000_000)


@router.post("/documents/extract-text")
def extract_text(body: ExtractIn, _: User = Depends(current_user)):
    """Reads text out of an uploaded .txt/.md/.docx/.pdf so Job Match can use it. Nothing is stored."""
    try:
        return doc_text.from_base64(body.filename, body.content_base64)
    except doc_text.DocError as e:
        raise HTTPException(422, str(e))


@router.post("/students/{student_id}/job-match")
def job_match(student_id: str, body: JobMatchIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    if len(body.job_description.strip()) < 40:
        raise HTTPException(422, "Please paste the full job description (at least a few lines).")
    if len(body.resume_text.strip()) < 80:
        raise HTTPException(422, "Please paste your resume text (at least a few lines).")
    s = db.get(Student, student_id)
    if not s:
        raise HTTPException(404, "Student not found")
    assessed = {} if s.status == "new" else services.skills_dict(s)  # no tested skills yet for new students
    analysis = jobmatch.analyze(body.job_description, body.resume_text, assessed, body.job_title.strip())
    extra = jobmatch_ai.enhance(analysis, body.job_description, body.resume_text, feature_llm["jobmatch"])
    analysis["source"] = extra["source"]
    if extra["source"] == "llm":
        analysis["ai_summary"] = extra["summary"]
        analysis["recommendations"] = extra["recommendations"]
    log = JobMatchLog(student_id=student_id, job_title=analysis["job_title"], score=analysis["score"],
                      verdict=analysis["verdict"], payload=analysis)
    db.add(log)
    db.commit()
    return {**analysis, "created_at": log.created_at.isoformat(timespec="minutes")}


@router.get("/students/{student_id}/job-matches")
def job_match_history(student_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ensure_access(db, user, student_id)
    rows = db.scalars(select(JobMatchLog).where(JobMatchLog.student_id == student_id)
                      .order_by(JobMatchLog.id.desc()).limit(8)).all()
    return [{"id": r.id, "job_title": r.job_title or "Untitled role", "score": r.score, "verdict": r.verdict,
             "created_at": r.created_at.isoformat(timespec="minutes")} for r in rows]
