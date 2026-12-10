"""CSV import wizard: upload -> map columns -> validate/preview -> confirm (background) -> history & error export."""
from typing import Dict, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import emailer, import_service
from ..db import get_db
from ..ml import common_import as ci
from ..models import ImportJob, Student, User
from ..rbac import importer

router = APIRouter(prefix="/api/imports", tags=["imports"])
SOURCES = ("CSV_IMPORT",)


class PreviewIn(BaseModel):
    filename: str = Field("upload.csv", max_length=200)
    csv_text: str = Field(min_length=10, max_length=8_000_000)


class ValidateIn(BaseModel):
    mapping: Dict[str, Optional[str]]
    update_existing: bool = True
    send_invitations: bool = True
    cohort_duration: str = Field("auto", pattern="^(auto|3|6|none)$")   # length for cohorts this file creates


def _own(db: Session, user: User, jid: int) -> ImportJob:
    job = db.get(ImportJob, jid)
    if not job or (user.role == "mentor" and job.created_by != user.id):
        raise HTTPException(404, "Import not found")
    return job


def _out(j: ImportJob, with_errors=False) -> dict:
    d = {"id": j.id, "filename": j.filename, "status": j.status, "source": j.source, "total_rows": j.total_rows,
         "created": j.created_count, "updated": j.updated_count, "skipped": j.skipped_count, "error_count": j.error_count,
         "created_by": j.created_by_name, "created_at": j.created_at.isoformat(timespec="minutes"),
         "finished_at": j.finished_at.isoformat(timespec="minutes") if j.finished_at else None}
    if with_errors:
        d["errors"] = (j.errors or [])[:200]
    return d


class TestMailIn(BaseModel):
    to: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.get("/mail-status")
def mail_status(_: User = Depends(importer)):
    return emailer.mail_status()


@router.post("/test-email")
def test_email(body: TestMailIn, _: User = Depends(importer)):
    """Admin only: send one real test message so e-mail problems are found before an import."""
    try:
        emailer.send_test(body.to.strip())
    except Exception as e:  # noqa: BLE001 - show the transport's own reason (wrong password, blocked port, ...)
        raise HTTPException(502, f"Could not send: {str(e)[:200]}")
    return {"message": f"Test e-mail sent to {body.to.strip()}. Check the inbox (and spam)."}


@router.get("/template")
def template(_: User = Depends(importer)):
    return {"filename": "students_common_template.csv", "csv": ci.template_csv(), "columns": ci.TEMPLATE_COLUMNS,
            "notes": ["Required: name and email. Every other column is optional.",
                      "Leave a cell blank when a value is unknown - blanks are stored as unknown, never as 0.",
                      "Scores and percentages are 0-100. Counts are whole numbers.",
                      "mentor_email (admins only) must be the e-mail of an existing, active mentor; otherwise the row is rejected."]}


@router.post("/preview")
def preview(body: PreviewIn, db: Session = Depends(get_db), user: User = Depends(importer)):
    try:
        df = ci.parse(body.csv_text)
    except Exception:
        raise HTTPException(422, "Could not read this file as CSV. Check that it is comma-separated text.")
    if df.empty:
        raise HTTPException(422, "The file has a header but no data rows.")
    headers = list(df.columns)
    mapping = ci.suggest_mapping(headers)
    job = ImportJob(filename=body.filename[:200], status="preview", source="CSV_IMPORT", csv_text=body.csv_text, mapping=mapping,
                    total_rows=len(df), created_by=user.id, created_by_name=user.full_name)
    db.add(job)
    db.commit()
    return {"job_id": job.id, "headers": headers, "total_rows": len(df), "mapping": mapping, "fields": list(ci.FIELDS),
            "required": ci.REQUIRED, "checks": ci.check_headers(headers, mapping),
            "sample": df.head(5).to_dict("records")}


@router.post("/{jid}/validate")
def validate(jid: int, body: ValidateIn, db: Session = Depends(get_db), user: User = Depends(importer)):
    job = _own(db, user, jid)
    if job.status not in ("preview", "validated"):
        raise HTTPException(409, "This import has already been processed.")
    df = ci.parse(job.csv_text)
    mapping = {k: (v or None) for k, v in body.mapping.items() if k in ci.FIELDS}
    checks = ci.check_headers(list(df.columns), mapping)
    if checks["errors"]:
        return {"ok": False, "checks": checks, "errors": [], "valid_rows": 0, "error_rows": 0}
    res = ci.validate_rows(df, mapping)
    bad = import_service.mentor_errors(db, user, res["rows"])
    if bad:
        bad_rows = {e["row"] for e in bad}
        res["errors"] = sorted(res["errors"] + bad, key=lambda e: e["row"])
        res["rows"] = [r for r in res["rows"] if r["row"] not in bad_rows]
        res["error_rows"] += len(bad_rows)
    emails = {r["data"]["email"] for r in res["rows"]}
    existing = set(db.scalars(select(Student.email).where(Student.email.in_(emails))).all()) if emails else set()
    job.mapping, job.options, job.status = mapping, {"update_existing": body.update_existing, "send_invitations": body.send_invitations, "cohort_duration": body.cohort_duration}, "validated"
    job.error_count = len(res["errors"])
    job.errors = res["errors"][:500]
    db.commit()
    return {"ok": True, "checks": checks, "total_rows": res["total"], "valid_rows": len(res["rows"]), "error_rows": res["error_rows"],
            "will_create": len(emails - existing), "will_update": len(emails & existing), "errors": res["errors"][:100],
            "preview": [r["data"] for r in res["rows"][:10]]}


@router.post("/{jid}/confirm")
def confirm(jid: int, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(importer)):
    job = _own(db, user, jid)
    if job.status != "validated":
        raise HTTPException(409, "Validate the import before confirming it.")
    job.status = "processing"
    db.commit()
    bg.add_task(import_service.process_job, job.id)
    return _out(job)


@router.get("")
def history(db: Session = Depends(get_db), user: User = Depends(importer)):
    q = select(ImportJob).order_by(ImportJob.id.desc()).limit(100)
    if user.role == "mentor":
        q = q.where(ImportJob.created_by == user.id)
    return [_out(j) for j in db.scalars(q).all()]


@router.get("/{jid}")
def detail(jid: int, db: Session = Depends(get_db), user: User = Depends(importer)):
    return _out(_own(db, user, jid), with_errors=True)


@router.get("/{jid}/errors.csv", response_class=PlainTextResponse)
def errors_csv(jid: int, db: Session = Depends(get_db), user: User = Depends(importer)):
    job = _own(db, user, jid)
    return PlainTextResponse(ci.errors_csv(job.errors or []), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="import_{jid}_errors.csv"'})
