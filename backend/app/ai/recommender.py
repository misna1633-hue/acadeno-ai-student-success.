"""Structured AI recommendations: a deterministic rule engine grounded in the student's data,
optionally rewritten / personalised by an LLM (with strict JSON validation + fallback)."""
import json
import re
from typing import Optional

from .llm import LLMClient

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _rec(priority, category, title, action, reason, timeframe, audience="student"):
    return {"priority": priority, "category": category, "title": title, "action": action,
            "reason": reason, "timeframe": timeframe, "audience": audience}


def rule_based(profile: dict) -> list:
    s, pred = profile["student"], profile["prediction"]
    gap_items, plan = profile["skill_gap"]["items"], profile["learning_plan"]
    ready, role = profile["readiness"], profile["target_role"]
    recs = []
    level = pred["risk_level"]

    if level in ("high", "medium"):
        recs.append(_rec("high" if level == "high" else "medium", "Intervention",
                         "Mentor check-in this week",
                         "Book a 20-minute 1:1 with the mentor to agree on a 2-week recovery plan.",
                         f"Engagement-risk model flags {pred['risk_prob']:.0%} probability of disengagement "
                         f"(segment: {pred['segment']}).", "This week", "mentor"))
    if s["attendance_pct"] < 75:
        recs.append(_rec("high" if s["attendance_pct"] < 65 else "medium", "Attendance",
                         "Recover attendance",
                         "Attend every live session for the next 3 weeks and watch missed recordings within 48 hours.",
                         f"Attendance is {s['attendance_pct']:.0f}% (target 80%+).", "3 weeks"))
    if s["days_since_last_login"] >= 7 or profile["features"].get("recent_drop", 0) < -0.25:
        recs.append(_rec("high", "Engagement", "Re-engage with the LMS",
                         "Set a fixed 45-minute daily learning slot and complete one pending module per day.",
                         f"Last LMS login was {s['days_since_last_login']} days ago and weekly activity is falling.",
                         "2 weeks"))
    if s["assignments_submitted_pct"] < 75 or s["late_submissions"] >= 4:
        recs.append(_rec("medium", "Discipline", "Clear the submission backlog",
                         "List pending assignments, submit the oldest first, and ask the mentor for a deadline extension plan.",
                         f"{s['assignments_submitted_pct']:.0f}% of assignments submitted, {s['late_submissions']} late.",
                         "2 weeks"))
    if pred["predicted_score"] < 55:
        recs.append(_rec("high", "Academics", "Targeted academic support",
                         "Join the weekly doubt-clearing session and redo the two lowest-scoring module tests.",
                         f"Predicted final score is {pred['predicted_score']:.0f}/100.", "4 weeks"))
    for p in plan:
        recs.append(_rec("high" if p["to"] - p["from"] >= 25 else "medium", "Skill gap",
                         f"Close the {p['label']} gap for {role}",
                         f"Study: {', '.join(p['topics'][:2])}. Then build: {p['project']}",
                         f"{p['label']} is {p['from']:.0f}/100 vs {p['to']} expected for {role}.", "3-4 weeks"))
    if s["projects_completed"] < 3 or s["project_quality_score"] < 60:
        recs.append(_rec("medium", "Portfolio", "Strengthen your project portfolio",
                         f"Complete one more end-to-end project: {profile['role_project']}",
                         f"{s['projects_completed']} projects at quality {s['project_quality_score']:.0f}/100; "
                         "recruiters expect 3+ solid projects.", "4-6 weeks"))
    comm = 0.5 * profile["skills"].get("communication", 0) + 0.5 * s["mock_interview_score"]
    if comm < 60:
        recs.append(_rec("medium", "Interview", "Practise interviews weekly",
                         "Do 2 mock interviews per week using the STAR method and record yourself explaining a project.",
                         f"Communication/interview score is {comm:.0f}/100.", "4 weeks"))
    if s["resume_score"] < 60:
        recs.append(_rec("low", "Resume", "Rework your resume", "Attend the resume workshop and get one mentor review.",
                         f"Resume score is {s['resume_score']:.0f}/100.", "2 weeks"))
    if ready["score"] >= 75:
        recs.append(_rec("medium", "Placement", "Start applying", f"Shortlist 10 {role} openings and request a referral review.",
                         f"Readiness is {ready['score']:.0f}/100 ({ready['band']}).", "This week"))
    if not recs:
        recs.append(_rec("low", "Growth", "Keep the momentum",
                         "Pick a stretch project slightly above your current level and share it with your mentor.",
                         "No risk signals detected.", "Ongoing"))
    recs.sort(key=lambda r: PRIORITY_ORDER[r["priority"]])
    return recs[:8]


def _summary(profile: dict) -> str:
    s, p, r = profile["student"], profile["prediction"], profile["readiness"]
    return (f"{s['name']} is predicted to finish at {p['predicted_score']:.0f}/100 with {p['risk_level']} engagement risk. "
            f"Placement readiness is {r['score']:.0f}/100 ({r['band']}) for {profile['target_role']}; "
            f"the biggest skill gap is {profile['skill_gap']['items'][0]['label']}.")


def _extract_json(text: str) -> Optional[dict]:
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def context_for_llm(profile: dict) -> dict:
    s = profile["student"]
    return {
        "student": {k: s[k] for k in ("name", "course", "cohort", "attendance_pct", "avg_assessment_score",
                                       "assignments_submitted_pct", "late_submissions", "projects_completed",
                                       "project_quality_score", "lms_hours_per_week", "days_since_last_login",
                                       "mock_interview_score", "resume_score")},
        "prediction": profile["prediction"],
        "risk_drivers": [{"feature": d["label"], "direction": d["direction"]} for d in profile["drivers"]["risk_drivers"][:4]],
        "readiness": {"score": profile["readiness"]["score"], "band": profile["readiness"]["band"],
                      "components": {c["label"]: c["score"] for c in profile["readiness"]["components"]}},
        "target_role": profile["target_role"],
        "top_skill_gaps": [{k: i[k] for k in ("label", "score", "required")} for i in profile["skill_gap"]["items"][:4]],
        "best_role_fits": [{"role": r["role"], "fit": r["fit"]} for r in profile["role_fits"][:3]],
    }


SYSTEM = ("You are the learning-success advisor inside Acadeno's student platform. Use ONLY the JSON facts given. "
          "Never invent scores, courses, companies or placement guarantees. Be specific, encouraging and practical. "
          "Reply with a single JSON object and nothing else.")


def generate(profile: dict, llm: LLMClient) -> dict:
    base = rule_based(profile)
    out = {"source": "rules", "summary": _summary(profile), "recommendations": base}
    if not llm.available:
        return out
    prompt = (
        "Student facts:\n" + json.dumps(context_for_llm(profile)) +
        "\n\nDraft recommendations from the rule engine:\n" + json.dumps(base) +
        '\n\nRewrite them into a personalised plan. Return JSON: {"summary": "<2 sentences>", "recommendations": '
        '[{"priority":"high|medium|low","category":"...","title":"...","action":"<concrete, 1-2 sentences>",'
        '"reason":"<cite the student\'s actual numbers>","timeframe":"...","audience":"student|mentor"}]} '
        "with at most 6 items, ordered by priority.")
    data = _extract_json(llm.complete(SYSTEM, [{"role": "user", "content": prompt}], max_tokens=1400, json_mode=True))
    try:
        recs = [r for r in data["recommendations"] if all(k in r for k in ("priority", "title", "action", "reason"))]
        if recs and isinstance(data.get("summary"), str):
            for r in recs:
                r["priority"] = r["priority"] if r["priority"] in PRIORITY_ORDER else "medium"
                r.setdefault("category", "Plan"); r.setdefault("timeframe", "Next 2-4 weeks"); r.setdefault("audience", "student")
            out = {"source": "llm", "summary": data["summary"], "recommendations": recs[:6]}
    except Exception:
        out["source"] = "rules (llm output invalid)"
    return out
