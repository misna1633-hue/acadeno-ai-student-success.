"""AI Student Assistant - answers 'what to learn next', 'which skills to improve', 'what project to do'.

Two modes: (1) LLM mode, grounded on the student's own data; (2) offline intent-based answers built from the same data.
"""
import json
import re
from typing import List, Optional

from .llm import LLMClient
from .recommender import context_for_llm

SUGGESTIONS = ["What should I learn next?", "Which skills should I improve for my target role?",
               "Which project should I build?", "Which job roles fit me best?", "Am I placement ready?",
               "Why am I flagged as at risk?", "How can I improve my interview score?"]

INTENTS = [
    ("risk", r"\b(risk|flag|drop ?out|disengag|behind|falling)\b"),
    ("readiness", r"\b(ready|readiness|placement|placed|hire|hiring|job.?ready)\b"),
    ("project", r"\b(project|portfolio|build|capstone)\b"),
    ("role_fit", r"\b(role|career|which job|job roles?|fit|suit)\b"),
    ("interview", r"\b(interview|communicat|resume|cv|hr round)\b"),
    ("skills", r"\b(skill|improve|weak|gap|strengthen)\b"),
    ("learn_next", r"\b(learn|study|next|course|topic|roadmap|start)\b"),
    ("greeting", r"\b(hi|hello|hey|help)\b"),
]


def detect_intent(q: str) -> str:
    q = q.lower()
    for name, pat in INTENTS:
        if re.search(pat, q):
            return name
    return "unknown"


def _offline(intent: str, p: dict) -> str:
    s, pred, ready, role = p["student"], p["prediction"], p["readiness"], p["target_role"]
    gaps = [i for i in p["skill_gap"]["items"] if i["gap"] > 0]
    first = s["name"].split()[0]
    if intent == "learn_next" and gaps:
        g = p["learning_plan"][0]
        return (f"{first}, for **{role}** your most valuable next step is **{g['label']}** "
                f"(you: {g['from']:.0f}, expected: {g['to']}). Start with: " + "; ".join(g["topics"]) +
                f". Then prove it by building: {g['project']}")
    if intent == "skills":
        if not gaps:
            return f"You already meet every skill requirement for {role}. Deepen one skill with a stretch project."
        lines = [f"- {g['label']}: {g['score']:.0f}/{g['required']} ({g['status']})" for g in gaps[:4]]
        return f"Skills to improve for **{role}**, in priority order:\n" + "\n".join(lines)
    if intent == "project":
        extra = ""
        if gaps:
            extra = f" To also close your biggest gap ({p['learning_plan'][0]['label']}): {p['learning_plan'][0]['project']}"
        return f"For **{role}** I recommend: {p['role_project']}{extra}"
    if intent == "role_fit":
        lines = [f"- {r['role']} - fit {r['fit']:.0f}%" + (f" (work on {', '.join(r['top_gaps'])})" if r["top_gaps"] else "")
                 for r in p["role_fits"][:3]]
        return "Your best-matching roles right now:\n" + "\n".join(lines)
    if intent == "readiness":
        weakest = min(ready["components"], key=lambda c: c["score"])
        return (f"Your placement readiness is **{ready['score']:.0f}/100 ({ready['band']})** for {role}. "
                f"Your weakest area is **{weakest['label']}** ({weakest['score']:.0f}/100). "
                f"Estimated placement likelihood from past cohorts at this level: {p['placement_probability']:.0%}.")
    if intent == "risk":
        if pred["risk_level"] == "low":
            return f"You are currently low risk ({pred['risk_prob']:.0%}). Keep your attendance and weekly activity steady."
        drivers = ", ".join(f"{d['label']} ({d['direction']})" for d in p["drivers"]["risk_drivers"][:3])
        return (f"The model rates your engagement risk as **{pred['risk_level']} ({pred['risk_prob']:.0%})**. "
                f"Main factors: {drivers}. Use the What-if tab to see which habit change helps most.")
    if intent == "interview":
        comm = 0.5 * p["skills"].get("communication", 0) + 0.5 * s["mock_interview_score"]
        return (f"Your communication & interview score is {comm:.0f}/100 (mock interviews: {s['mock_interview_score']:.0f}, "
                f"resume: {s['resume_score']:.0f}). Do 2 mock interviews weekly with the STAR method, record a 5-minute project "
                "walkthrough, and get one mentor resume review.")
    return ("I can help with what to learn next, which skills to improve, which project to build, best-fit roles, "
            "your placement readiness and why you were flagged. What would you like to know?")


ASSISTANT_SYSTEM = (
    "You are the AI Student Assistant for Acadeno, an EdTech training institute. Answer ONLY about the student's learning, "
    "skills, projects, placements and study habits, using the JSON facts provided. If asked about anything else, politely steer "
    "back. Never invent numbers, courses or companies, never promise a job, and don't reveal other students' data. "
    "Be concise (max ~150 words), specific, and use short bullet points when listing steps.\n")


def answer(question: str, profile: dict, history: List[dict], llm: LLMClient) -> dict:
    intent = detect_intent(question)
    if llm.available:
        msgs = [{"role": m["role"], "content": m["content"]} for m in history[-8:] if m["role"] in ("user", "assistant")]
        msgs.append({"role": "user", "content": question})
        text = llm.complete(ASSISTANT_SYSTEM + "Student facts: " + json.dumps(context_for_llm(profile)), msgs, max_tokens=500)
        if text:
            return {"answer": text, "source": "llm", "intent": intent, "suggestions": SUGGESTIONS[:3]}
    return {"answer": _offline(intent, profile), "source": "rules", "intent": intent, "suggestions": SUGGESTIONS[:4]}
