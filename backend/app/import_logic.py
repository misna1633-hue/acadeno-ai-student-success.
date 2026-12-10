"""Pure mapping from a validated common-schema row to Student column values (no DB, unit-tested)."""
from typing import Dict, Set, Tuple

# common-schema field -> nullable Student column (same name unless listed)
DIRECT = ["average_marks", "aptitude_score", "coding_score", "communication_skill_score",
          "assignments_completed", "assignments_total", "login_count", "activity_count"]
LEGACY = ["attendance_pct", "avg_assessment_score", "assignments_submitted_pct", "lms_logins_per_week"]


def row_updates(data: Dict[str, object]) -> Tuple[Dict[str, object], Set[str]]:
    """Only non-None values are returned: a blank cell never erases or zeroes an existing value.

    Second item = the legacy NOT NULL columns that now hold a real value.
    """
    up: Dict[str, object] = {k: data[k] for k in DIRECT if data.get(k) is not None}
    legacy: Dict[str, object] = {}
    if data.get("attendance_percentage") is not None:
        legacy["attendance_pct"] = data["attendance_percentage"]
    if data.get("assessment_score") is not None:
        legacy["avg_assessment_score"] = data["assessment_score"]
    elif data.get("average_marks") is not None:
        legacy["avg_assessment_score"] = data["average_marks"]
    done, total = data.get("assignments_completed"), data.get("assignments_total")
    if done is not None and total:
        legacy["assignments_submitted_pct"] = round(min(100.0, 100.0 * done / total), 1)
    if data.get("login_count") is not None:
        legacy["lms_logins_per_week"] = round(data["login_count"] / 4.3, 2)
    up.update(legacy)
    return up, set(legacy)


def has_metrics(data: Dict[str, object]) -> bool:
    keys = ["attendance_percentage", "average_marks", "assessment_score", "aptitude_score", "coding_score",
            "communication_skill_score", "assignments_completed", "login_count", "activity_count"]
    return any(data.get(k) is not None for k in keys)
