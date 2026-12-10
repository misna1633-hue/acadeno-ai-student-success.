"""Common-schema CSV import (pure Python/pandas - no DB): header validation, column mapping, row validation.

Blank cells become None (unknown) - never 0.
"""
import io
import re
from typing import Dict, List, Optional

import pandas as pd

MAX_ROWS = 5000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,16}$")

# target field -> (kind, min, max)
FIELDS: Dict[str, tuple] = {
    "student_id": ("id", None, None), "name": ("text", None, None), "email": ("email", None, None),
    "cohort": ("text", None, None), "mentor_email": ("email", None, None), "course": ("text", None, None),
    "attendance_percentage": ("pct", 0, 100), "average_marks": ("pct", 0, 100), "assessment_score": ("pct", 0, 100),
    "aptitude_score": ("pct", 0, 100), "coding_score": ("pct", 0, 100), "communication_skill_score": ("pct", 0, 100),
    "assignments_completed": ("num", 0, 10000), "assignments_total": ("int", 0, 10000),
    "login_count": ("int", 0, 100000), "activity_count": ("int", 0, 1000000),
}
REQUIRED = ["name", "email"]  # an identity is needed to create an account; everything else may be unknown
TEMPLATE_COLUMNS = ["student_id", "name", "email", "course", "cohort", "mentor_email", "attendance_percentage", "average_marks",
                    "assessment_score", "assignments_completed", "login_count", "activity_count", "aptitude_score",
                    "coding_score", "communication_skill_score"]
SYNONYMS = {
    "student_id": ["studentid", "id", "student_no", "roll_no", "rollno", "learner_id"],
    "name": ["student_name", "full_name", "fullname", "learner_name"],
    "email": ["email_address", "e-mail", "mail", "student_email"],
    "cohort": ["batch", "cohort_name", "group", "class"],
    "mentor_email": ["mentor", "mentor_id", "mentor_mail", "assigned_mentor", "mentor_e-mail"],
    "course": ["program", "programme", "course_name"],
    "attendance_percentage": ["attendance", "attendance_pct", "attendance_%", "attendance_percent"],
    "average_marks": ["avg_marks", "marks", "average_score", "mean_marks", "gpa_percent"],
    "assessment_score": ["assessment", "avg_assessment_score", "test_score", "assessment_avg"],
    "assignments_completed": ["assignments", "assignments_done", "assignments_submitted"],
    "assignments_total": ["total_assignments", "assignments_assigned"],
    "login_count": ["logins", "lms_logins", "login_counts"],
    "activity_count": ["activities", "activity", "lms_activity", "events"],
    "aptitude_score": ["aptitude", "aptitude_test"],
    "coding_score": ["coding", "programming_score", "coding_test"],
    "communication_skill_score": ["communication", "communication_score", "soft_skills"],
}


def norm(h: str) -> str:
    return re.sub(r"[^a-z0-9%]+", "_", str(h).strip().lower()).strip("_")


def template_csv() -> str:
    rows = [["ACD-0901", "Asha Verma", "asha.verma@example.com", "Data Science & AI", "Jan Cohort", "", 82, 71, 68, 14, 22, 130, 64, 70, 58],
            ["", "Rahul Nair", "rahul.nair@example.com", "Full Stack Development", "Jan Cohort", "", 61, "", 55, "", 9, 40, "", 48, ""]]
    return pd.DataFrame(rows, columns=TEMPLATE_COLUMNS).to_csv(index=False)


def parse(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text.lstrip("﻿")), dtype=str, keep_default_na=False, skipinitialspace=True)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def suggest_mapping(headers: List[str]) -> Dict[str, Optional[str]]:
    """target field -> CSV header (or None). Exact name first, then known synonyms."""
    by_norm = {norm(h): h for h in headers}
    out: Dict[str, Optional[str]] = {}
    used = set()
    for field in FIELDS:
        hit = by_norm.get(field) or next((by_norm[norm(s)] for s in SYNONYMS.get(field, []) if norm(s) in by_norm and by_norm[norm(s)] not in used), None)
        if hit and hit not in used:
            used.add(hit)
        out[field] = hit
    return out


def check_headers(headers: List[str], mapping: Dict[str, Optional[str]]) -> Dict[str, list]:
    errors, warnings = [], []
    if len(set(norm(h) for h in headers)) != len(headers):
        errors.append("Duplicate column names in the header row.")
    for f in REQUIRED:
        if not mapping.get(f):
            errors.append(f"Required column '{f}' is not mapped.")
    for h in mapping.values():
        if h and h not in headers:
            errors.append(f"Mapped column '{h}' does not exist in the file.")
    mapped = {h for h in mapping.values() if h}
    unmapped = [h for h in headers if h not in mapped]
    if unmapped:
        warnings.append("Ignored columns: " + ", ".join(unmapped[:10]) + ("..." if len(unmapped) > 10 else ""))
    missing = [f for f in FIELDS if not mapping.get(f) and f not in REQUIRED]
    if missing:
        warnings.append("Not provided (will be stored as unknown, not zero): " + ", ".join(missing))
    return {"errors": errors, "warnings": warnings}


def _num(raw: str, lo, hi, integer: bool):
    s = raw.strip().replace("%", "").replace(",", "")
    v = float(s)  # ValueError for text
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("not a number")
    if v < lo or v > hi:
        raise ValueError(f"must be between {lo} and {hi}")
    if integer and abs(v - round(v)) > 1e-9:
        raise ValueError("must be a whole number")
    return int(round(v)) if integer else round(v, 2)


def validate_rows(df: pd.DataFrame, mapping: Dict[str, Optional[str]], max_errors: int = 500) -> Dict:
    """Returns {rows: [{row, data}], errors: [{row, column, message}], total, error_rows}."""
    errors: List[dict] = []
    rows: List[dict] = []
    seen_id, seen_email = {}, {}
    if len(df) > MAX_ROWS:
        return {"rows": [], "errors": [{"row": 0, "column": "", "message": f"Too many rows ({len(df)}); the limit is {MAX_ROWS}."}],
                "total": len(df), "error_rows": len(df)}
    bad = set()
    for idx, rec in enumerate(df.to_dict("records")):
        rn = idx + 2  # spreadsheet row number (header is row 1)
        data: Dict[str, object] = {}
        row_err = []
        for field, (kind, lo, hi) in FIELDS.items():
            col = mapping.get(field)
            raw = (rec.get(col, "") if col else "").strip()
            if raw == "" or raw.lower() in ("na", "n/a", "null", "none", "-"):
                data[field] = None
                if field in REQUIRED:
                    row_err.append((field, "is required"))
                continue
            try:
                if kind == "pct":
                    data[field] = _num(raw, lo, hi, False)
                elif kind == "num":
                    data[field] = _num(raw, lo, hi, False)
                elif kind == "int":
                    data[field] = _num(raw, lo, hi, True)
                elif kind == "email":
                    if not EMAIL_RE.match(raw) or len(raw) > 160:
                        raise ValueError("not a valid e-mail address")
                    data[field] = raw.lower()
                elif kind == "id":
                    if not ID_RE.match(raw):
                        raise ValueError("use letters, digits, - or _ (max 16)")
                    data[field] = raw.upper()
                else:
                    if len(raw) > 120:
                        raise ValueError("too long")
                    data[field] = " ".join(raw.split())
            except ValueError as e:
                data[field] = None
                row_err.append((field, f"'{raw[:30]}' {e}" if "must" in str(e) or "valid" in str(e) or "use" in str(e) or "too" in str(e) or "whole" in str(e) else f"'{raw[:30]}' is not a number"))
        if data.get("assignments_total") and data.get("assignments_completed") is not None \
                and data["assignments_completed"] > data["assignments_total"]:
            row_err.append(("assignments_completed", "is larger than assignments_total"))
        sid, em = data.get("student_id"), data.get("email")
        if sid and sid in seen_id:
            row_err.append(("student_id", f"duplicate of row {seen_id[sid]} in this file"))
        elif sid:
            seen_id[sid] = rn
        if em and em in seen_email:
            row_err.append(("email", f"duplicate of row {seen_email[em]} in this file"))
        elif em:
            seen_email[em] = rn
        if row_err:
            bad.add(rn)
            for c, m in row_err:
                if len(errors) < max_errors:
                    errors.append({"row": rn, "column": c, "message": m})
        else:
            rows.append({"row": rn, "data": data})
    return {"rows": rows, "errors": errors, "total": len(df), "error_rows": len(bad)}


def errors_csv(errors: List[dict]) -> str:
    return pd.DataFrame(errors, columns=["row", "column", "message"]).to_csv(index=False)
