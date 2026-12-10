"""Resume <-> job-description compatibility checker (transparent, rule-based NLP; no network needed).

Steps: extract skills from both texts with a lexicon -> weight JD skills (required vs preferred) -> score coverage,
cross-check against the student's *assessed* skill scores, check experience and resume quality -> feedback + actions.
"""
import re
from typing import Dict, List, Optional

from .catalog import RESOURCES, SKILLS

# (canonical name, category, catalogue skill key or None, synonyms)
LEXICON = [
    ("Python", "Programming", "python", ["python", "pandas", "numpy"]),
    ("SQL", "Data", "sql", ["sql", "mysql", "postgresql", "postgres", "sql server", "t-sql", "sqlite", "oracle sql"]),
    ("Statistics", "Data", "statistics", ["statistics", "statistical", "hypothesis testing", "a/b testing", "regression analysis"]),
    ("Machine Learning", "AI", "machine_learning", ["machine learning", "scikit-learn", "sklearn", "xgboost", "random forest", "predictive model"]),
    ("Deep Learning", "AI", "deep_learning", ["deep learning", "neural network", "tensorflow", "pytorch", "keras", "cnn"]),
    ("NLP & GenAI", "AI", "nlp_genai", ["nlp", "natural language", "llm", "large language model", "generative ai", "genai", "rag", "langchain", "prompt engineering", "transformers", "openai"]),
    ("Data Visualization", "Data", "data_visualization", ["data visualization", "data visualisation", "matplotlib", "seaborn", "plotly", "tableau", "dashboard"]),
    ("Excel & Power BI", "Data", "excel_powerbi", ["excel", "power bi", "powerbi", "dax", "power query"]),
    ("JavaScript & React", "Programming", "javascript_react", ["javascript", "react", "reactjs", "react.js", "typescript", "redux", "next.js", "vue", "angular", "html", "css"]),
    ("Backend & APIs", "Programming", "backend_apis", ["rest api", "restful", "api development", "fastapi", "django", "flask", "node.js", "nodejs", "express", "spring boot", "microservices", "backend"]),
    ("Cloud & Deployment", "Engineering", "cloud_deployment", ["aws", "azure", "gcp", "google cloud", "docker", "kubernetes", "ci/cd", "devops", "terraform", "cloud"]),
    ("Git & Version Control", "Engineering", "git_version_control", ["git", "github", "gitlab", "version control"]),
    ("DSA & Problem Solving", "Programming", "dsa_problem_solving", ["data structures", "algorithms", "dsa", "problem solving", "leetcode", "competitive programming"]),
    ("Communication", "Professional", "communication", ["communication", "presentation skills", "stakeholder", "teamwork", "collaboration"]),
    ("Java", "Programming", None, ["java"]),
    ("C/C++", "Programming", None, ["c++", "c programming"]),
    ("C#/.NET", "Programming", None, ["c#", ".net", "asp.net"]),
    ("MongoDB / NoSQL", "Data", None, ["mongodb", "nosql", "cassandra", "redis"]),
    ("Big Data (Spark/Hadoop)", "Data", None, ["spark", "pyspark", "hadoop", "hive", "kafka"]),
    ("ETL & Data Pipelines", "Data", None, ["etl", "elt", "airflow", "data pipeline", "data warehouse", "dbt"]),
    ("Linux", "Engineering", None, ["linux", "bash", "shell scripting"]),
    ("Agile / Scrum", "Professional", None, ["agile", "scrum", "jira", "kanban"]),
    ("Business Analysis", "Professional", None, ["requirements gathering", "business analysis", "brd", "kpi", "business requirements"]),
    ("Testing / QA", "Engineering", None, ["unit testing", "pytest", "junit", "selenium", "test automation", "qa"]),
]
PREFERRED_MARK = ("preferred", "nice to have", "nice-to-have", "bonus", "good to have", "desirable", "a plus", "is a plus", "plus point")
PREF_HEAD = re.compile(r"(preferred|nice to have|nice-to-have|good to have|bonus|desirable)")
REQ_HEAD = re.compile(r"(requirements?|required|responsibilit|qualifications?|must have|what you|skills)")
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)")
ACTION_VERBS = ("built", "developed", "designed", "implemented", "led", "created", "analyzed", "analysed", "improved",
                "reduced", "increased", "deployed", "automated", "optimized", "optimised", "managed", "delivered",
                "trained", "evaluated", "engineered", "launched", "migrated")


def _pattern(term: str):
    return re.compile(r"(?<![a-z0-9+#])" + re.escape(term) + r"(?![a-z0-9+#])")


_PATTERNS = {name: [_pattern(t) for t in syns] for name, _, _, syns in LEXICON}
_META = {name: (cat, key) for name, cat, key, _ in LEXICON}


def _mentions(text: str, name: str) -> int:
    return sum(len(p.findall(text)) for p in _PATTERNS[name])


def extract_skills(text: str) -> Dict[str, int]:
    low = text.lower()
    out = {n: _mentions(low, n) for n in _PATTERNS}
    return {n: c for n, c in out.items() if c}


def analyze_jd(jd: str) -> Dict[str, dict]:
    """skill -> {level: required|preferred, mentions, weight}"""
    found = extract_skills(jd)
    level: Dict[str, str] = {}
    mode = "required"
    for line in jd.splitlines():
        low = line.lower().strip()
        if not low:
            continue
        if len(low) < 60 and PREF_HEAD.search(low):
            mode = "preferred"
        elif len(low) < 60 and REQ_HEAD.search(low) and not PREF_HEAD.search(low):
            mode = "required"
        for seg in re.split(r"[;]|\.\s", low):
            seg_mode = "preferred" if any(m in seg for m in PREFERRED_MARK) else mode
            for name in found:
                if _mentions(seg, name):
                    if level.get(name) != "required":
                        level[name] = seg_mode
    out = {}
    for name, count in found.items():
        lv = level.get(name, "required")
        out[name] = {"level": lv, "mentions": count, "weight": (2 if lv == "required" else 1) + (0.5 if count >= 2 else 0)}
    return out


def _years(text: str, only_experience_lines: bool = True) -> Optional[int]:
    vals = []
    for line in text.lower().splitlines():
        if only_experience_lines and "experience" not in line and "exp" not in line:
            continue
        vals += [int(m.group(1)) for m in YEARS.finditer(line)]
    return max(vals) if vals else None


def resume_checks(resume: str) -> List[dict]:
    low = resume.lower()
    words = len(re.findall(r"\w+", resume))
    lines = [re.sub(r"^[\s\-\*\u2022\u25cf>]+", "", l).strip() for l in resume.splitlines() if l.strip()]
    no_years = re.sub(r"\b(19|20)\d{2}\b", "", resume)
    numeric_lines = [l for l in re.sub(r"\b(19|20)\d{2}\b", "", "\n".join(lines)).splitlines()
                     if re.search(r"\d+(\.\d+)?\s?(%|x\b|k\b|\+)|\b\d{2,}\b", l)]
    verb_lines = [l for l in lines if l.lower().split(" ")[0].strip(",:") in ACTION_VERBS]
    sections = [s for s in ("education", "skills", "projects", "experience", "certification", "summary", "objective") if s in low]
    return [
        {"key": "contact", "label": "Contact details", "ok": bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", resume)),
         "tip": "Add a professional e-mail address (and phone number) at the top."},
        {"key": "links", "label": "GitHub / LinkedIn links", "ok": "github.com" in low or "linkedin.com" in low,
         "tip": "Link your GitHub and LinkedIn so recruiters can verify your projects."},
        {"key": "sections", "label": "Clear sections (skills, projects, education)", "ok": len(sections) >= 4,
         "tip": "Use clear headings: Summary, Skills, Projects, Education, Certifications."},
        {"key": "length", "label": "Sensible length (150-900 words)", "ok": 150 <= words <= 900,
         "tip": "Aim for one page (about 300-600 words); cut filler or add detail as needed."},
        {"key": "numbers", "label": "Quantified achievements", "ok": len(numeric_lines) >= 3,
         "tip": "Add numbers: dataset size, accuracy, % improvement, users, time saved."},
        {"key": "verbs", "label": "Strong action verbs", "ok": len(verb_lines) >= 3,
         "tip": "Start bullets with verbs such as Built, Deployed, Reduced, Automated."},
    ]


def _band(score: float) -> str:
    return "Strong match" if score >= 75 else "Good match with gaps" if score >= 55 else "Partial match" if score >= 35 else "Low match"


def analyze(jd: str, resume: str, assessed: Optional[Dict[str, float]] = None, job_title: str = "") -> dict:
    assessed = assessed or {}
    jd_sk, res_sk = analyze_jd(jd), extract_skills(resume)
    matched, missing = [], []
    for name, info in sorted(jd_sk.items(), key=lambda kv: -kv[1]["weight"]):
        cat, key = _META[name]
        item = {"skill": name, "category": cat, "level": info["level"], "weight": info["weight"], "catalog_key": key,
                "assessed": round(assessed[key], 1) if key and key in assessed else None}
        (matched if name in res_sk else missing).append(item)
    total_w = sum(i["weight"] for i in matched + missing)
    coverage = 100 * sum(i["weight"] for i in matched) / total_w if total_w else 0.0

    # verified proficiency: JD skills that map to the 14 assessed skills, target 70/100
    ver = [(i["weight"], min(i["assessed"] / 70, 1)) for i in matched + missing if i["assessed"] is not None]
    verified = 100 * sum(w * v for w, v in ver) / sum(w for w, _ in ver) if ver else None

    jd_years, res_years = _years(jd), _years(resume)
    exp_score = None
    if jd_years:
        exp_score = 100 * min((res_years or 0) / jd_years, 1)

    checks = resume_checks(resume)
    quality = 100 * sum(c["ok"] for c in checks) / len(checks)

    parts = [("Skill coverage", coverage, 55), ("Assessed proficiency", verified, 15),
             ("Experience", exp_score, 10), ("Resume quality", quality, 20)]
    used = [(n, s, w) for n, s, w in parts if s is not None]
    wsum = sum(w for _, _, w in used)
    score = round(sum(s * w for _, s, w in used) / wsum, 1) if wsum else 0.0
    components = [{"label": n, "score": round(s, 1) if s is not None else None, "weight": round(100 * w / wsum) if s is not None else 0}
                  for n, s, w in parts]

    claimed_weak = [n for n in res_sk if _META[n][1] and _META[n][1] in assessed and assessed[_META[n][1]] < 50 and n in jd_sk]
    unclaimed_strong = [i["skill"] for i in missing if i["assessed"] is not None and i["assessed"] >= 65]
    extras = [n for n in res_sk if n not in jd_sk][:8]

    feedback = [f"Your resume covers {len(matched)} of {len(matched) + len(missing)} skills in this job description "
                f"({coverage:.0f}% weighted by importance)."] if total_w else [
        "I could not find recognisable technical skills in the job description. Paste the full responsibilities and requirements."]
    req_missing = [i["skill"] for i in missing if i["level"] == "required"]
    if req_missing:
        feedback.append("Required skills missing from your resume: " + ", ".join(req_missing[:6]) + ".")
    if unclaimed_strong:
        feedback.append("You score well on " + ", ".join(unclaimed_strong) + " in your assessments but it is not on your resume, so add it.")
    if claimed_weak:
        feedback.append("Your resume lists " + ", ".join(claimed_weak) + ", but your assessed level is still below 50/100. Expect to be tested on it.")
    if jd_years:
        feedback.append(f"The role asks for about {jd_years}+ years of experience; "
                        + (f"your resume suggests {res_years}." if res_years else "your resume does not state years of experience, so frame projects and internships as experience."))
    failed = [c for c in checks if not c["ok"]]
    feedback.append(f"Resume quality: {len(checks) - len(failed)} of {len(checks)} checks passed" + (f" (needs work: {', '.join(c['label'].lower() for c in failed[:3])})." if failed else "."))

    recs: List[dict] = []
    for i in [m for m in missing if m["level"] == "required"][:3]:
        if i["catalog_key"]:
            topics, project = RESOURCES[i["catalog_key"]]
            recs.append({"priority": "high", "category": "Skill gap", "title": f"Learn {i['skill']}",
                         "action": f"Study {', '.join(topics[:2])}. Then build: {project} Add it to your Projects section.",
                         "reason": "Required by the job description and missing from your resume."
                                   + (f" Your assessed level is {i['assessed']:.0f}/100." if i["assessed"] is not None else "")})
        else:
            recs.append({"priority": "high", "category": "Skill gap", "title": f"Show evidence of {i['skill']}",
                         "action": f"Complete a small hands-on project using {i['skill']} (1-2 weeks), publish it on GitHub and list it on your resume.",
                         "reason": "Required by the job description and missing from your resume."})
    if unclaimed_strong:
        recs.append({"priority": "high", "category": "Resume quick win", "title": "Add skills you already have",
                     "action": "Add " + ", ".join(unclaimed_strong) + " to your Skills section and mention it in a project bullet.",
                     "reason": "Your assessments show proficiency that the resume does not."})
    if claimed_weak:
        recs.append({"priority": "medium", "category": "Credibility", "title": "Back up what you claim",
                     "action": "Practise " + ", ".join(claimed_weak) + " with a mentor and retake the assessment before the interview.",
                     "reason": "Resume claims are higher than your assessed level."})
    for i in [m for m in missing if m["level"] == "preferred"][:2]:
        recs.append({"priority": "low", "category": "Nice to have", "title": f"Optional: {i['skill']}",
                     "action": f"If time allows, add a mini-project with {i['skill']} to stand out.", "reason": "Listed as preferred, not required."})
    for c in failed[:3]:
        recs.append({"priority": "medium" if c["key"] in ("numbers", "sections", "verbs") else "low", "category": "Resume",
                     "title": f"Fix: {c['label']}", "action": c["tip"], "reason": "Failed an automated resume check."})
    if jd_years and (res_years or 0) < jd_years:
        recs.append({"priority": "medium", "category": "Experience", "title": "Bridge the experience gap",
                     "action": "Add internships, freelance or open-source work, and describe capstone projects as real-world experience with outcomes.",
                     "reason": f"Role expects about {jd_years}+ years."})
    if score >= 75:
        recs.append({"priority": "medium", "category": "Apply", "title": "Tailor and apply",
                     "action": "Mirror the job's keywords in your summary and top three bullets, then apply and ask a mentor for a referral.",
                     "reason": f"Compatibility is {score:.0f}/100."})
    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: order[r["priority"]])

    return {"job_title": job_title, "score": score, "verdict": _band(score), "components": components,
            "matched": matched, "missing": missing, "extras": extras, "experience": {"required_years": jd_years, "resume_years": res_years},
            "resume_checks": checks, "feedback": feedback, "recommendations": recs[:8],
            "stats": {"jd_skills": len(jd_sk), "resume_skills": len(res_sk), "resume_words": len(re.findall(r"\w+", resume))}}
