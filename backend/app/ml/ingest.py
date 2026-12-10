"""CSV import: parsing + row-level validation (pure pandas, no DB).

Rows with problems are skipped and reported with row number + column + reason; valid rows are returned clean.
"""
import io
import re
from typing import Dict, List, Set

import pandas as pd

from .catalog import COURSE_BASE, SKILL_KEYS
from .features import WEEK_COLS

MAX_ROWS = 5000
IDENT = re.compile(r"^[A-Za-z0-9_-]{1,16}$")

TEXT_REQUIRED = ["name", "course", "cohort"]
PCT_COLS = ["attendance_pct", "avg_assessment_score", "assignments_submitted_pct", "project_quality_score",
            "mock_interview_score", "resume_score"]
RANGE_COLS = {  # numeric column -> (min, max, integer_only)
    **{c: (0, 100, False) for c in PCT_COLS},
    "late_submissions": (0, 200, True), "projects_completed": (0, 50, True), "forum_posts": (0, 5000, True),
    "days_since_last_login": (0, 730, True), "certifications": (0, 50, True),
    "lms_logins_per_week": (0, 100, False), "lms_hours_per_week": (0, 60, False),
    **{f"skill_{k}": (0, 100, False) for k in SKILL_KEYS},
    **{c: (0, 100, False) for c in WEEK_COLS},
}
REQUIRED = TEXT_REQUIRED + [c for c in RANGE_COLS if c not in WEEK_COLS]
OPTIONAL = ["student_id", "email"] + WEEK_COLS


def template_csv() -> str:
    cols = ["student_id", "email"] + TEXT_REQUIRED + [c for c in RANGE_COLS if c not in WEEK_COLS] + WEEK_COLS
    sample = {"student_id": "", "email": "", "name": "Asha Verma", "course": "Data Science & AI", "cohort": "Oct-2026",
              "attendance_pct": 82, "avg_assessment_score": 68, "assignments_submitted_pct": 90, "project_quality_score": 64,
              "mock_interview_score": 58, "resume_score": 61, "late_submissions": 2, "projects_completed": 3,
              "forum_posts": 5, "days_since_last_login": 1, "certifications": 1, "lms_logins_per_week": 7,
              "lms_hours_per_week": 6.5}
    rows = []
    for i in range(2):
        r = {**sample, "name": ["Asha Verma", "Rahul Nair"][i], "attendance_pct": [82, 61][i],
             "days_since_last_login": [1, 9][i]}
        for k in SKILL_KEYS:
            r[f"skill_{k}"] = [60, 35][i] if k not in ("communication", "git_version_control") else [55, 30][i]
        for j, w in enumerate(WEEK_COLS):
            r[w] = [60 + j, 70 - 5 * j][i]
        rows.append(r)
    return pd.DataFrame(rows, columns=cols).to_csv(index=False)


def parse_csv(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text.lstrip("\ufeff")), dtype=str, keep_default_na=False, skipinitialspace=True)
    df.columns = [re.sub(r"\s+", "_", str(c).strip().lower()) for c in df.columns]
    return df


def validate(df: pd.DataFrame, max_errors: int = 200) -> Dict:
    """Returns {rows: [clean dict], errors: [{row, column, message}], warnings: [str], total}."""
    errors: List[dict] = []
    warnings: List[str] = []
    total = len(df)
    if total == 0:
        return {"rows": [], "errors": [{"row": 0, "column": "", "message": "The file has no data rows."}], "warnings": [], "total": 0}
    if total > MAX_ROWS:
        return {"rows": [], "errors": [{"row": 0, "column": "", "message": f"Too many rows ({total}). Upload at most {MAX_ROWS} at a time."}],
                "warnings": [], "total": total}
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        return {"rows": [], "total": total, "warnings": [],
                "errors": [{"row": 0, "column": ", ".join(missing), "message": "Required column(s) missing. Download the template to see the expected columns."}]}
    have_weeks = [c for c in WEEK_COLS if c in df.columns]
    if have_weeks and len(have_weeks) < len(WEEK_COLS):
        return {"rows": [], "total": total, "warnings": [],
                "errors": [{"row": 0, "column": ", ".join(c for c in WEEK_COLS if c not in df.columns),
                            "message": "Provide all 8 weekly activity columns or none of them."}]}
    if not have_weeks:
        warnings.append("No weekly activity columns found: activity trend features are set to neutral for these students.")

    clean, seen, unknown_courses = [], set(), set()
    for idx, raw in df.iterrows():
        rown = idx + 2  # +1 header, +1 for 1-based
        bad = []
        row: dict = {}

        def err(col, msg):
            bad.append({"row": rown, "column": col, "message": msg})

        for col in TEXT_REQUIRED:
            v = str(raw[col]).strip()
            if not v:
                err(col, "is empty")
            row[col] = v[:120]
        sid = str(raw.get("student_id", "")).strip().upper()
        if sid and not IDENT.match(sid):
            err("student_id", "use up to 16 letters, digits, '-' or '_'")
        if sid and sid in seen:
            err("student_id", f"duplicate of an earlier row ({sid})")
        row["student_id"] = sid
        email = str(raw.get("email", "")).strip().lower()
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            err("email", "is not a valid e-mail address")
        row["email"] = email
        for col, (lo, hi, integer) in RANGE_COLS.items():
            if col in WEEK_COLS and not have_weeks:
                continue
            text = str(raw[col]).strip()
            try:
                v = float(text)
            except ValueError:
                err(col, f"'{text}' is not a number" if text else "is empty")
                continue
            if not (lo <= v <= hi):
                err(col, f"{v:g} is outside {lo}-{hi}")
                continue
            if integer and v != int(v):
                err(col, f"{v:g} must be a whole number")
                continue
            row[col] = int(v) if integer else round(v, 2)
        if row.get("course") and row["course"] not in COURSE_BASE:
            unknown_courses.add(row["course"])
        if bad:
            errors.extend(bad)
        else:
            if not have_weeks:
                flat = min(100.0, row["lms_logins_per_week"] * 10)
                for c in WEEK_COLS:
                    row[c] = flat
            if sid:
                seen.add(sid)
            clean.append(row)
    if unknown_courses:
        warnings.append("Course not in the standard list (a best-fit role is used instead of a default): "
                        + ", ".join(sorted(unknown_courses)))
    return {"rows": clean, "errors": errors[:max_errors], "error_count": len(errors), "warnings": warnings, "total": total}
