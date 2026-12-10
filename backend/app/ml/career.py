"""Placement-readiness scoring, skill-gap analysis and job-role recommendation.

Everything here is deterministic and transparent (no black box) so mentors can explain every number.
"""
import math
from typing import Dict, List, Optional

from .catalog import RESOURCES, SKILLS, SKILL_KEYS

# ---- transparent readiness framework (weights sum to 100) -----------------------------------
READINESS_WEIGHTS = [
    ("technical", "Technical skills (role fit)", 30),
    ("projects", "Projects & portfolio", 20),
    ("assessments", "Assessment performance", 15),
    ("communication", "Communication & interviews", 15),
    ("resume", "Resume & certifications", 5),
    ("engagement", "Attendance & consistency", 15),
]
BANDS = [(75, "Placement ready"), (60, "Almost ready"), (40, "Developing"), (0, "Early stage")]


def _band(score: float) -> str:
    return next(name for cut, name in BANDS if score >= cut)


def skill_gap(skills: Dict[str, float], role: dict) -> dict:
    """Weighted coverage of a role's requirements. role['skills'] = {skill: (required, weight)}."""
    items, num, den = [], 0.0, 0.0
    for key, (req, weight) in role["skills"].items():
        score = float(skills.get(key, 0))
        coverage = min(score / req, 1.0)
        num += weight * coverage
        den += weight
        gap = max(0.0, req - score)
        ratio = score / req
        status = "strong" if ratio >= 1 else "developing" if ratio >= 0.75 else "weak" if ratio >= 0.5 else "missing"
        items.append({
            "skill": key, "label": SKILLS[key][0], "score": round(score, 1), "required": req,
            "weight": weight, "gap": round(gap, 1), "status": status, "priority": round(gap * weight, 1),
        })
    items.sort(key=lambda i: i["priority"], reverse=True)
    return {"match": round(100 * num / den, 1) if den else 0.0, "items": items}


def _cosine(skills: Dict[str, float], role: dict) -> float:
    a = [float(skills.get(k, 0)) for k in SKILL_KEYS]
    b = [float(role["skills"].get(k, (0, 0))[0]) for k in SKILL_KEYS]
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


def recommend_roles(skills: Dict[str, float], roles: Dict[str, dict]) -> List[dict]:
    """fit = 70% weighted requirement coverage + 30% cosine similarity of the skill profile."""
    out = []
    for name, role in roles.items():
        gap = skill_gap(skills, role)
        fit = 0.7 * gap["match"] + 0.3 * 100 * _cosine(skills, role)
        out.append({
            "role": name, "fit": round(fit, 1), "coverage": gap["match"],
            "description": role.get("description", ""),
            "top_gaps": [i["label"] for i in gap["items"] if i["gap"] > 0][:2],
        })
    out.sort(key=lambda r: r["fit"], reverse=True)
    return out


def readiness_score(student: dict, skills: Dict[str, float], roles: Dict[str, dict],
                    target_role: Optional[str] = None) -> dict:
    """student: dict with the raw student columns. Returns score 0-100, band, and per-component breakdown."""
    best = recommend_roles(skills, roles)[0]["role"]
    role_name = target_role if target_role in roles else best
    technical = skill_gap(skills, roles[role_name])["match"]
    projects = min(student["projects_completed"] / 4, 1) * 50 + 0.5 * student["project_quality_score"]
    assessments = student["avg_assessment_score"]
    comm = 0.5 * skills.get("communication", 0) + 0.5 * student["mock_interview_score"]
    resume = 0.8 * student["resume_score"] + 0.2 * min(student["certifications"] / 3, 1) * 100
    engagement = (0.5 * student["attendance_pct"] + 0.3 * student["assignments_submitted_pct"]
                  + 0.2 * min(student["lms_hours_per_week"] / 10, 1) * 100)
    raw = dict(technical=technical, projects=projects, assessments=assessments,
               communication=comm, resume=resume, engagement=engagement)
    comps, total = [], 0.0
    for key, label, weight in READINESS_WEIGHTS:
        value = max(0.0, min(100.0, raw[key]))
        contrib = value * weight / 100
        total += contrib
        comps.append({"key": key, "label": label, "weight": weight, "score": round(value, 1),
                      "contribution": round(contrib, 1)})
    total = round(total, 1)
    return {"score": total, "band": _band(total), "components": comps,
            "target_role": role_name, "best_fit_role": best}


def learning_plan(gap_items: List[dict], limit: int = 3) -> List[dict]:
    plan = []
    for item in [i for i in gap_items if i["gap"] > 0][:limit]:
        topics, project = RESOURCES[item["skill"]]
        plan.append({"skill": item["skill"], "label": item["label"], "from": item["score"],
                     "to": item["required"], "topics": topics, "project": project})
    return plan
