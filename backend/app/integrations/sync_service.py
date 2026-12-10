"""Runs a connector end-to-end: fetch -> map -> validate -> upsert (through the same import pipeline as CSV) -> record history."""
from datetime import datetime

from sqlalchemy import select

from ..models import ImportJob, Student, SyncRun, User, WeeklyMetric
from .base_connector import BaseConnector, ConnectorError
from .data_mapping import to_rows
from .data_validation import to_csv_text, validate_records
from .simulated_lms import SimulatedLMS


LMS_COHORT = "LMS Cohort"


def registry():
    from .csv_connector import CsvConnector
    from .real_lms_connector import RealLmsConnector
    from ..config import settings
    out = {"csv": CsvConnector(), "real": RealLmsConnector()}
    if settings.ENABLE_SIMULATED_LMS:               # the simulator invents students, so it is only offered when asked for
        out["simulated"] = SimulatedLMS()
    return out


def run_sync(db, connector: BaseConnector, actor: User) -> SyncRun:
    from ..import_service import process_job  # local: avoid import cycle

    run = SyncRun(connector=connector.name, mode=connector.mode, triggered_by=actor.full_name)
    db.add(run)
    db.commit()
    try:
        records = connector.fetch_students()
        run.fetched = len(records)
        rows = to_rows(records)
        for r in rows:
            r["cohort"] = r.get("cohort") or LMS_COHORT   # LMS-imported students live in their own cohort, apart from the classroom cohorts
        res = validate_records(rows)
        run.errors = res["errors"][:200]
        job = ImportJob(kind="sync", filename=f"{connector.name} sync", status="processing", source=connector.source_id,
                        csv_text=to_csv_text(rows), mapping=res["mapping"], options={"update_existing": True},
                        total_rows=len(rows), created_by=actor.id, created_by_name=actor.full_name)
        db.add(job)
        db.commit()
        process_job(job.id)
        db.refresh(job)
        run.created_count, run.updated_count, run.skipped_count = job.created_count, job.updated_count, job.skipped_count
        run.errors = (job.errors or [])[:200]
        run.status = "done" if job.status == "done" else "failed"
        if isinstance(connector, SimulatedLMS):
            _store_history(db, connector, records)
    except ConnectorError as e:
        run.status, run.errors = "failed", [{"row": 0, "column": "", "message": str(e)}]
    except Exception as e:  # noqa: BLE001
        run.status, run.errors = "failed", [{"row": 0, "column": "", "message": f"Sync stopped: {e}"}]
    run.finished_at = datetime.utcnow()
    db.commit()
    return run


def _store_history(db, connector: SimulatedLMS, records):
    emails = {r["external_id"]: r["email"].lower() for r in records}
    ids = dict(db.execute(select(Student.email, Student.student_id).where(Student.email.in_(list(emails.values())))).all())
    existing = {(w.student_id, w.week_start) for w in db.scalars(select(WeeklyMetric).where(WeeklyMetric.source == connector.source_id)).all()}
    for ext, weeks in connector.weekly_history(records).items():
        sid = ids.get(emails[ext])
        if not sid:
            continue
        for w in weeks:
            if (sid, w["week_start"]) not in existing:
                db.add(WeeklyMetric(student_id=sid, source=connector.source_id, **w))
    db.commit()
