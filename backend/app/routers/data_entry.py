"""Admin/mentor data entry: CSV import and structured mentor assessments."""
import re
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_predictor
from ..ml import ingest, rubrics
from ..ml.catalog import SKILL_KEYS
from ..models import MentorAssessment, Student, StudentSkill, User
from .. import audit
from ..migrate import derive_common_fields
from ..rbac import ensure_access, importer, staff_user
from ..security import hash_password
from .registry import _cohort_for, _unusable_password
from ..services import refresh_predictions

router = APIRouter(prefix="/api/admin", tags=["data-entry"])
STUDENT_FIELDS = ["attendance_pct", "avg_assessment_score", "assignments_submitted_pct", "late_submissions",
                  "projects_completed", "project_quality_score", "lms_logins_per_week", "lms_hours_per_week",
                  "forum_posts", "days_since_last_login", "mock_interview_score", "resume_score", "certifications"]


# --------------------------------------------------------------------------- CSV import
class ImportIn(BaseModel):
    csv_text: str = Field(min_length=10, max_length=8_000_000)
    dry_run: bool = True


@router.get("/import/template")
def import_template(_: User = Depends(importer)):
    return {"filename": "students_template.csv", "csv": ingest.template_csv(),
            "notes": ["student_id and email are optional (generated when blank). Existing student_id values are updated.",
                      "Weekly activity columns are optional: provide all 8 or none.",
                      "Scores are 0-100. Rows with problems are skipped and listed."]}


@router.post("/import")
def import_students(body: ImportIn, db: Session = Depends(get_db), user: User = Depends(importer),
                    predictor=Depends(get_predictor)):
    try:
        df = ingest.parse_csv(body.csv_text)
    except Exception:
        raise HTTPException(422, "Could not read this file as CSV. Check it is comma-separated text.")
    res = ingest.validate(df)
    rows = res["rows"]

    existing: Dict[str, Student] = {s.student_id: s for s in db.scalars(select(Student)).all()}
    email_owner = {s.email: s.student_id for s in existing.values()}
    nums = [int(m.group(1)) for sid in existing if (m := re.match(r"^ACD-(\d+)$", sid))]
    next_n = (max(nums) if nums else 0) + 1

    errors: List[dict] = list(res["errors"])
    todo, created, updated = [], 0, 0
    used_ids = set(existing)
    for i, r in enumerate(rows):
        r = dict(r)
        if not r["student_id"]:
            while f"ACD-{next_n:04d}" in used_ids:
                next_n += 1
            r["student_id"] = f"ACD-{next_n:04d}"
        sid = r["student_id"]
        used_ids.add(sid)
        r["email"] = r["email"] or (existing[sid].email if sid in existing else f"{sid.lower().replace('-', '')}@acadeno.demo")
        if email_owner.get(r["email"], sid) != sid:
            errors.append({"row": 0, "column": "email", "message": f"{r['email']} already belongs to {email_owner[r['email']]} (student {sid} skipped)"})
            continue
        email_owner[r["email"]] = sid
        todo.append(r)
        if sid in existing:
            updated += 1
        else:
            created += 1
    out = {"dry_run": body.dry_run, "total_rows": res["total"], "created": created, "updated": updated,
           "skipped": res["total"] - len(todo), "errors": errors[:50], "error_count": res.get("error_count", len(errors)) + (len(errors) - len(res["errors"])),
           "warnings": res["warnings"]}
    if body.dry_run or not todo:
        return out

    users_by_email = {u.email: u for u in db.scalars(select(User)).all()}
    touched: List[Student] = []
    for r in todo:
        s = existing.get(r["student_id"])
        weekly = [float(r[f"week{k}_activity"]) for k in range(1, 9)]
        if s is None:
            s = Student(student_id=r["student_id"], name=r["name"], email=r["email"], course=r["course"], cohort=r["cohort"],
                        weekly_activity=weekly, **{f: r[f] for f in STUDENT_FIELDS})
            c = _cohort_for(db, r["cohort"])
            s.cohort_id, s.data_source = (c.id if c else None), "CSV_IMPORT"
            s.mentor_id = user.id if user.role == "mentor" else None
            db.add(s)
            u = users_by_email.get(s.email)
            if u is None:  # pending account: the student activates it through an invitation (sent from User Management)
                db.add(User(email=s.email, password_hash=_unusable_password(), full_name=s.name, role="student",
                            student_id=s.student_id, account_status="pending", created_by=user.id))
            elif u.role == "student" and not u.student_id:  # student already in the registry: link the learning profile
                u.student_id = s.student_id
            existing[s.student_id] = s
        else:
            s.name, s.course, s.cohort, s.weekly_activity = r["name"], r["course"], r["cohort"], weekly
            for f in STUDENT_FIELDS:
                setattr(s, f, r[f])
            ensure_access(db, user, s.student_id)
            if s.status == "new":  # first full data load: the student becomes part of the analytics
                s.status = "active"
        have = {row.skill: row for row in s.skill_rows}  # update in place (avoids unique-key clashes)
        for k in SKILL_KEYS:
            if k in have:
                have[k].score = float(r[f"skill_{k}"])
            else:
                s.skill_rows.append(StudentSkill(skill=k, score=float(r[f"skill_{k}"])))
        s.unknown_fields = None
        s.data_source = s.data_source if s.data_source not in (None, "", "MANUAL") else "CSV_IMPORT"
        db.flush()
        db.refresh(s)
        for k, v in derive_common_fields(s, {r2.skill: r2.score for r2 in s.skill_rows}).items():
            setattr(s, k, v)
        touched.append(s)
    db.commit()
    refresh_predictions(db, predictor, touched)
    audit.log(db, user, "csv_import_legacy", "import", "", {"created": created, "updated": updated})
    out["message"] = f"Imported {created} new and {updated} updated students. New accounts are pending: send invitations from User Management."
    return out


# --------------------------------------------------------------------------- mentor assessments
class AssessmentIn(BaseModel):
    student_id: str
    kind: str
    title: str = Field("", max_length=160)
    ratings: Dict[str, int]
    comments: str = Field("", max_length=2000)
    counts_as_new_project: bool = True


@router.get("/rubrics")
def get_rubrics(_: User = Depends(staff_user)):
    return rubrics.rubric_payload()


def _assessment_out(a: MentorAssessment) -> dict:
    return {"id": a.id, "student_id": a.student_id, "kind": a.kind, "title": a.title, "ratings": a.ratings, "score": a.score,
            "comments": a.comments, "changes": a.changes, "assessor": a.assessor,
            "created_at": a.created_at.isoformat(timespec="minutes")}


@router.post("/assessments")
def create_assessment(body: AssessmentIn, db: Session = Depends(get_db), user: User = Depends(staff_user),
                      predictor=Depends(get_predictor)):
    s = ensure_access(db, user, body.student_id.strip().upper())
    if s.status == "left":
        raise HTTPException(422, "This student has left the program. Reinstate them in the Student registry to add assessments.")
    try:
        score, ratings = rubrics.rubric_score(body.kind, body.ratings)
    except ValueError as e:
        raise HTTPException(422, str(e))
    p = s.prediction
    before_pred = {"readiness": p.readiness_score, "risk_prob": p.risk_prob, "predicted_score": p.predicted_score} if p else None
    current = {f: getattr(s, f) for f in STUDENT_FIELDS}
    changes = rubrics.apply_assessment(current, body.kind, score, body.counts_as_new_project)
    diff = {}
    for field, new in changes.items():
        diff[field] = {"from": current[field], "to": new}
        setattr(s, field, new)
    if s.status == "new":          # the first assessment makes a new student visible with real scores
        s.status = "active"
    rec = MentorAssessment(student_id=s.student_id, kind=body.kind, title=body.title.strip(), ratings=ratings, score=score,
                           comments=body.comments.strip(), changes=diff, assessor=user.full_name)
    db.add(rec)
    db.commit()
    try:
        refresh_predictions(db, predictor, [s])      # the assessment is already saved; a scoring problem must not turn it into an error
    except Exception:  # noqa: BLE001
        db.rollback()
        import logging
        logging.getLogger(__name__).exception("prediction refresh failed after assessment %s", rec.id)
    p = s.prediction
    impact = None
    if before_pred and p:
        impact = {"readiness": {"from": before_pred["readiness"], "to": p.readiness_score},
                  "risk_prob": {"from": before_pred["risk_prob"], "to": p.risk_prob},
                  "predicted_score": {"from": before_pred["predicted_score"], "to": p.predicted_score}}
    return {**_assessment_out(rec), "impact": impact}


@router.get("/assessments")
def list_assessments(student_id: Optional[str] = None, limit: int = 30, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    stmt = select(MentorAssessment).order_by(MentorAssessment.id.desc()).limit(min(limit, 100))
    if user.role == "mentor":
        from ..rbac import scope_condition
        stmt = stmt.where(MentorAssessment.student_id.in_(select(Student.student_id).where(scope_condition(db, user))))
    if student_id:
        stmt = stmt.where(MentorAssessment.student_id == student_id.strip().upper())
    return [_assessment_out(a) for a in db.scalars(stmt).all()]
