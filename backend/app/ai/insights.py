"""Evidence-backed, RULE-BASED insights and a keyword 'Ask AI' router. No language model is involved and nothing is invented:
every insight carries the numbers that triggered it, and unsupported questions get an honest 'I can't answer that from the data'.
"""
import re
from typing import Dict, List

from .. import analytics2 as A


def generate(rows: List[Dict], trend: List[Dict] = None, max_items: int = 4) -> List[Dict]:
    out: List[Dict] = []
    n = len(rows)
    if n == 0:
        return [{"id": "empty", "severity": "info", "title": "No students in scope yet",
                 "detail": "Import students or run the simulated LMS sync to see insights.", "evidence": {}}]
    s = A.summary(rows)
    high = s["high_risk"]
    if high:
        out.append({"id": "high-risk", "severity": "high" if high / n >= 0.15 else "medium",
                    "title": f"{high} of {n} students are flagged high risk",
                    "detail": "Review the Students Requiring Attention table; scores support a mentor's judgement and are not a decision.",
                    "evidence": {"high_risk": high, "students": n, "pct": round(100 * high / n, 1)}})
    sk = [x for x in A.skill_summary(rows) if x["pct_below"] is not None and x["n"] >= 3]
    if sk:
        worst = max(sk, key=lambda x: x["pct_below"])
        if worst["pct_below"] >= 40:
            out.append({"id": "skill-gap", "severity": "medium", "title": f"{worst['skill']} is the widest skill gap",
                        "detail": f"{worst['pct_below']}% of students with a score are below the {worst['benchmark']:.0f} benchmark.",
                        "evidence": {"skill": worst["skill"], "pct_below": worst["pct_below"], "avg": worst["avg"], "n": worst["n"]}})
    coh = [c for c in A.by_cohort(rows) if c["students"] >= 3 and c["attendance"] is not None]
    if len(coh) >= 2:
        lo = min(coh, key=lambda c: c["attendance"])
        overall = s["avg_attendance"]["value"]
        if overall is not None and overall - lo["attendance"] >= 8:
            out.append({"id": "cohort-attendance", "severity": "medium", "title": f"{lo['cohort']} has the lowest attendance",
                        "detail": f"{lo['attendance']}% average attendance versus {overall}% across all students in scope.",
                        "evidence": {"cohort": lo["cohort"], "attendance": lo["attendance"], "overall": overall}})
    idle = A.inactive(rows, 14)
    if idle:
        out.append({"id": "inactive", "severity": "medium", "title": f"{len(idle)} students inactive for 14+ days",
                    "detail": "Based on the last recorded activity date.", "evidence": {"inactive": len(idle)}})
    unk = s["risk_unknown"]
    if unk:
        out.append({"id": "data-gaps", "severity": "info", "title": f"{unk} students lack data for a risk estimate",
                    "detail": "Fill in attendance, marks or engagement values (or sync them from the LMS) to score these students.",
                    "evidence": {"unscored": unk}})
    if trend and len(trend) >= 4:
        att = [t["attendance"] for t in trend if t["attendance"] is not None]
        if len(att) >= 4 and att[-1] - att[0] <= -5:
            out.append({"id": "attendance-trend", "severity": "medium", "title": "Attendance has been declining",
                        "detail": f"Average weekly attendance moved from {att[0]}% to {att[-1]}% over {len(att)} weeks.",
                        "evidence": {"first": att[0], "last": att[-1], "weeks": len(att)}})
    order = {"high": 0, "medium": 1, "info": 2}
    out.sort(key=lambda i: order[i["severity"]])
    return out[:max_items]


def ask(question: str, rows: List[Dict]) -> Dict:
    """Answers from the same analytics the dashboard shows. Returns {answer, evidence, supported}."""
    q = question.lower()
    n = len(rows)
    if n == 0:
        return {"supported": True, "answer": "There are no students in your scope yet.", "evidence": {}}
    s = A.summary(rows)
    if re.search(r"high.?risk|at.?risk|attention|struggl", q):
        att = A.attention(rows, 5)
        names = ", ".join(f"{a['name']} ({a['student_id']})" for a in att) or "none"
        return {"supported": True, "answer": f"{s['high_risk']} students are high risk and {s['medium_risk']} medium risk. Top of the list: {names}.",
                "evidence": {"high_risk": s["high_risk"], "medium_risk": s["medium_risk"]}}
    if re.search(r"skill|gap|weak", q):
        sk = sorted([x for x in A.skill_summary(rows) if x["avg"] is not None], key=lambda x: x["avg"])
        if not sk:
            return {"supported": True, "answer": "No skill scores are available yet.", "evidence": {}}
        w = sk[0]
        return {"supported": True, "answer": f"The weakest skill is {w['skill']} (average {w['avg']}, based on {w['n']} students).", "evidence": {"skill": w}}
    if re.search(r"attend", q):
        a = s["avg_attendance"]
        return {"supported": True, "answer": f"Average attendance is {a['value']}% (known for {a['n']} of {n} students)." if a["value"] is not None
                else "No attendance data is available.", "evidence": a}
    if re.search(r"placement|ready|readiness", q):
        r = s["avg_readiness"]
        return {"supported": True, "answer": f"{s['placement_ready']} students are placement ready. Average readiness is {r['value']} (n={r['n']}).",
                "evidence": {"placement_ready": s["placement_ready"], "avg_readiness": r}}
    if re.search(r"how many|count|total|students", q):
        return {"supported": True, "answer": f"{n} active students are in your scope.", "evidence": {"students": n}}
    return {"supported": False, "evidence": {},
            "answer": "I can't answer that from the data. Try asking about high-risk students, skill gaps, attendance, placement readiness or student counts."}
