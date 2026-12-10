"""Maps an LMS record (its own field names) to the common student schema."""
from typing import Dict, List

# common field <- LMS field
GENERIC_LMS_MAP = {
    "student_id": "external_id", "name": "full_name", "email": "email", "cohort": "batch", "course": "course",
    "attendance_percentage": "attendance_pct", "average_marks": "avg_grade", "assessment_score": "quiz_avg",
    "assignments_completed": "assignments_done", "assignments_total": "assignments_assigned",
    "login_count": "logins_30d", "activity_count": "events_30d", "aptitude_score": "aptitude",
    "coding_score": "coding", "communication_skill_score": "communication",
}


def map_record(rec: Dict, field_map: Dict[str, str] = None) -> Dict:
    fm = field_map or GENERIC_LMS_MAP
    out = {}
    for common, theirs in fm.items():
        v = rec.get(theirs)
        out[common] = None if v in ("", None) else v
    return out


def to_rows(records: List[Dict], field_map: Dict[str, str] = None) -> List[Dict]:
    return [map_record(r, field_map) for r in records]
