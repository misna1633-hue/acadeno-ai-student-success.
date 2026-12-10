"""Weekly progress: each week's attendance, project submissions and logins, combined into one weekly value.

The rule is deliberately simple and is shown to the student: the weekly value is the average of the parts that were
recorded for that week, where attendance and submissions are percentages and logins count as LOGINS_FOR_FULL a week = 100.
"""
import csv
import io
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple


LOGINS_FOR_FULL = 5.0
COLUMNS = ["student_id", "week_start", "attendance_pct", "submissions_pct", "logins"]
MAX_ROWS = 20000


def progress(attendance: Optional[float], submissions: Optional[float], logins: Optional[float]) -> Optional[float]:
    parts = []
    if attendance is not None:
        parts.append(float(attendance))
    if submissions is not None:
        parts.append(float(submissions))
    if logins is not None:
        parts.append(min(100.0, 100.0 * float(logins) / LOGINS_FOR_FULL))
    return round(sum(parts) / len(parts), 1) if parts else None


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def template_csv() -> str:
    return ",".join(COLUMNS) + "\n"


def _num(raw: str, lo: float, hi: float, name: str) -> Tuple[Optional[float], Optional[str]]:
    raw = (raw or "").strip()
    if raw == "":
        return None, None
    try:
        v = float(raw)
    except ValueError:
        return None, f"{name} must be a number"
    if not (lo <= v <= hi):
        return None, f"{name} must be between {lo:g} and {hi:g}"
    return v, None


def parse(csv_text: str) -> Tuple[List[Dict], List[Dict], int]:
    """-> (valid rows, errors, total data rows). Blank cells mean 'not recorded' and are never stored as 0."""
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("﻿")))
    heads = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in ("student_id", "week_start") if c not in heads]
    if missing or not any(c in heads for c in COLUMNS[2:]):
        raise ValueError("The file needs the columns student_id and week_start, and at least one of attendance_pct, submissions_pct, logins.")
    rows, errors, seen, total = [], [], set(), 0
    for i, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        total += 1
        if total > MAX_ROWS:
            raise ValueError(f"Too many rows (maximum {MAX_ROWS}).")
        problems = []
        sid = row.get("student_id", "")
        if not sid:
            problems.append("student_id is empty")
        try:
            wk = monday(datetime.strptime(row.get("week_start", ""), "%Y-%m-%d").date())
        except ValueError:
            wk = None
            problems.append("week_start must be a date like 2026-11-16")
        att, e1 = _num(row.get("attendance_pct", ""), 0, 100, "attendance_pct")
        sub, e2 = _num(row.get("submissions_pct", ""), 0, 100, "submissions_pct")
        log, e3 = _num(row.get("logins", ""), 0, 1000, "logins")
        problems += [e for e in (e1, e2, e3) if e]
        if not problems and att is None and sub is None and log is None:
            problems.append("no values in this row")
        if not problems and (sid, wk) in seen:
            problems.append("this student and week appear twice in the file")
        if problems:
            errors.append({"row": i, "student_id": sid, "problem": "; ".join(problems)})
            continue
        seen.add((sid, wk))
        rows.append({"row": i, "student_id": sid, "week_start": wk, "attendance_pct": att, "submissions_pct": sub, "logins": None if log is None else int(round(log))})
    return rows, errors, total


def apply(db, user, rows: List[Dict], errors: List[Dict], total: int, dry_run: bool) -> Dict:
    """Upserts one WeeklyMetric per student and week. Only non-blank cells are written."""
    from fastapi import HTTPException   # imported here so the rules above can be unit-tested without the web stack or database
    from sqlalchemy import select
    from .models import WeeklyMetric
    from .rbac import ensure_access
    created = updated = 0
    errs = list(errors)
    ok_students: Dict[str, bool] = {}
    for r in rows:
        sid = r["student_id"]
        if sid not in ok_students:
            try:
                ensure_access(db, user, sid)
                ok_students[sid] = True
            except HTTPException:
                ok_students[sid] = False
        if not ok_students[sid]:
            errs.append({"row": r["row"], "student_id": sid, "problem": "student not found, or not one of your students"})
            continue
        wm = db.scalar(select(WeeklyMetric).where(WeeklyMetric.student_id == sid, WeeklyMetric.week_start == r["week_start"]))
        is_new = wm is None
        if is_new:
            wm = WeeklyMetric(student_id=sid, week_start=r["week_start"], source="CSV_IMPORT")
        for f in ("attendance_pct", "submissions_pct", "logins"):
            if r[f] is not None:
                setattr(wm, f, r[f])
        if is_new:
            created += 1
            if not dry_run:
                db.add(wm)
        else:
            updated += 1
    if not dry_run:
        db.commit()
    errs.sort(key=lambda e: e["row"])
    return {"dry_run": dry_run, "total_rows": total, "created": created, "updated": updated, "skipped": total - created - updated,
            "error_count": len(errs), "errors": errs[:50]}


def weeks_for(db, student_id: str, limit: int = 8) -> List[Dict]:
    """The last recorded weeks that have at least one of the three measures, oldest first."""
    from sqlalchemy import select
    from .models import WeeklyMetric
    rows = db.scalars(select(WeeklyMetric).where(WeeklyMetric.student_id == student_id,
                      (WeeklyMetric.attendance_pct.is_not(None)) | (WeeklyMetric.submissions_pct.is_not(None)) | (WeeklyMetric.logins.is_not(None)))
                      .order_by(WeeklyMetric.week_start.desc()).limit(limit)).all()
    return [{"week_start": w.week_start.isoformat(), "attendance_pct": w.attendance_pct, "submissions_pct": w.submissions_pct, "logins": w.logins,
             "progress": progress(w.attendance_pct, w.submissions_pct, w.logins)} for w in reversed(rows)]
