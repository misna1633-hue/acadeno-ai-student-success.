"""Mentor rubrics: structured 1-5 ratings -> 0-100 scores -> updates to the student's metrics."""
from typing import Dict, Tuple

RUBRICS: Dict[str, dict] = {
    "project": {
        "label": "Project review",
        "criteria": [
            ("problem", "Problem definition", "Is the problem and the success measure clear?"),
            ("technical", "Technical approach", "Right methods, data handling and correctness?"),
            ("code", "Code quality", "Readable, structured, tested, version-controlled?"),
            ("docs", "Documentation", "README, data dictionary, how to run it?"),
            ("presentation", "Presentation & insight", "Can the student explain results and trade-offs?"),
        ],
    },
    "interview": {
        "label": "Mock interview",
        "criteria": [
            ("technical", "Technical knowledge", "Accuracy and depth of answers."),
            ("problem_solving", "Problem solving", "Structured thinking, handles hints well."),
            ("communication", "Communication", "Clear, concise, well organised."),
            ("projects", "Project explanation", "Explains own work and decisions convincingly."),
            ("professionalism", "Confidence & professionalism", "Composure, attitude, body language."),
        ],
    },
    "resume": {
        "label": "Resume review",
        "criteria": [
            ("structure", "Structure & formatting", "Clean, scannable, one or two pages."),
            ("impact", "Impact & numbers", "Achievements quantified, strong action verbs."),
            ("relevance", "Relevance to target role", "Skills and projects match the role."),
            ("clarity", "Clarity & language", "No errors, concise bullets."),
        ],
    },
}
SCALE = "1 = poor, 2 = weak, 3 = acceptable, 4 = good, 5 = excellent"


def rubric_payload() -> dict:
    return {"scale": SCALE, "rubrics": {k: {"label": v["label"], "criteria": [{"key": a, "label": b, "hint": c}
                                                                              for a, b, c in v["criteria"]]}
                                       for k, v in RUBRICS.items()}}


def rubric_score(kind: str, ratings: Dict[str, int]) -> Tuple[float, Dict[str, int]]:
    """Mean rating mapped linearly: 1 -> 0, 5 -> 100. Raises ValueError on bad input."""
    if kind not in RUBRICS:
        raise ValueError("kind must be project, interview or resume")
    keys = [c[0] for c in RUBRICS[kind]["criteria"]]
    missing = [k for k in keys if k not in ratings]
    if missing:
        raise ValueError("Please rate every criterion (missing: " + ", ".join(missing) + ")")
    clean = {}
    for k in keys:
        try:
            v = int(ratings[k])
        except (TypeError, ValueError):
            raise ValueError(f"Rating for {k} must be a whole number from 1 to 5")
        if not 1 <= v <= 5:
            raise ValueError(f"Rating for {k} must be from 1 to 5")
        clean[k] = v
    mean = sum(clean.values()) / len(clean)
    return round((mean - 1) / 4 * 100, 1), clean


def apply_assessment(current: dict, kind: str, score: float, counts_as_new: bool = True) -> dict:
    """Returns the student fields that change.

    project  : new completed project -> running average over projects (old quality weighs by projects done);
               otherwise a re-evaluation -> average of old and new.
    interview: latest interview weighs 60%, history 40%.
    resume   : latest review replaces the score.
    """
    if kind == "project":
        n, q = int(current.get("projects_completed") or 0), float(current.get("project_quality_score") or 0)   # unknown (blank) counts as 0
        if counts_as_new:
            new_q = score if n == 0 or q == 0 else (q * n + score) / (n + 1)
            return {"projects_completed": n + 1, "project_quality_score": round(new_q, 1)}
        return {"project_quality_score": round(score if q == 0 else (q + score) / 2, 1)}
    if kind == "interview":
        old = float(current.get("mock_interview_score") or 0)
        return {"mock_interview_score": round(score if old == 0 else 0.6 * score + 0.4 * old, 1)}
    if kind == "resume":
        return {"resume_score": round(score, 1)}
    raise ValueError("unknown kind")
