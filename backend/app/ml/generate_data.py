"""Synthetic student dataset generator (no real student data is ever used).

Latent traits (ability, diligence, motivation) drive every observable column, so the relationships
between attendance, assessments, projects and engagement look like a real EdTech cohort.

    python -m app.ml.generate_data --n 600
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .career import readiness_score
from .catalog import COURSE_BASE, ROLES, SKILL_KEYS
from .features import WEEK_COLS, engineer

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

FIRST = ["Aarav", "Diya", "Rohan", "Ananya", "Vikram", "Meera", "Karthik", "Priya", "Arjun", "Sneha", "Maya", "Noah", "Liam", "Emma", "Sophia", "Lucas", "Olivia", "Ethan", "Amara", "Zara", "Omar", "Leila", "Daniel", "Grace", "Samuel", "Hannah", "Isaac", "Naomi", "Elena", "Marcus", "Chloe", "Ryan", "Tara", "Jonas", "Lina", "Felix", "Nora", "Hugo", "Ivy", "Kai"]
LAST = ["Walker", "Brooks", "Carter", "Hughes", "Morgan", "Bennett", "Foster", "Hayes", "Reed", "Cole", "Dawson", "Ellis", "Grant", "Harper", "Keller", "Lawson", "Mason", "Nolan", "Parker", "Quinn", "Rowe", "Sutton", "Turner", "Wells", "Young", "Fischer", "Moreau", "Lindqvist", "Costa", "Novak", "Silva", "Rossi", "Park", "Chen", "Tanaka", "Haddad", "Mensah", "Okafor", "Santos", "Dubois"]


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


def generate(n: int = 600, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    courses = list(COURSE_BASE)
    course = rng.choice(courses, n, p=[0.35, 0.20, 0.25, 0.20])
    cohort = rng.choice(["Jan-2026", "Apr-2026", "Jul-2026"], n)

    ability = rng.normal(0, 1, n)
    diligence = 0.3 * ability + rng.normal(0, 0.95, n)
    motivation = 0.4 * diligence + rng.normal(0, 0.92, n)
    fading = rng.random(n) < (0.10 + 0.12 * (motivation < -0.5))  # students whose engagement is declining

    attendance = np.clip(78 + 9 * diligence + 4 * motivation - 4 * fading + rng.normal(0, 6, n), 30, 100)
    assessment = np.clip(66 + 12 * ability + 4 * diligence + rng.normal(0, 6, n), 15, 100)
    assignments = np.clip(82 + 9 * diligence + 3 * ability - 6 * fading + rng.normal(0, 7, n), 20, 100)
    late = rng.poisson(np.clip(2.5 - 1.1 * diligence + 1.5 * fading, 0.2, 8))
    projects = np.clip(np.round(2.4 + 0.8 * ability + 0.6 * diligence + rng.normal(0, 0.8, n)), 0, 6).astype(int)
    pq = np.where(projects > 0, np.clip(62 + 10 * ability + 4 * diligence + rng.normal(0, 8, n), 20, 100), 0)
    hours = np.clip(6 + 2.2 * diligence + 1.5 * motivation - 2 * fading + rng.normal(0, 1.5, n), 0.5, 20)
    logins = np.clip(np.round(7 + 2.5 * diligence + 2 * motivation - 2 * fading + rng.normal(0, 1.5, n)), 0, 25).astype(int)
    forum = rng.poisson(np.exp(0.9 + 0.4 * motivation + 0.2 * ability))
    dsl = np.clip(np.round(rng.exponential(2, n) + fading * rng.exponential(6, n)), 0, 30).astype(int)

    base_act = 52 + 10 * motivation + 8 * diligence
    drift = rng.normal(0, 0.8, n) - fading * rng.uniform(3, 7, n)
    weeks = np.clip(base_act[:, None] + drift[:, None] * np.arange(8)[None, :] + rng.normal(0, 6, (n, 8)), 0, 100)

    skills = {}
    for k in SKILL_KEYS:
        base = np.array([COURSE_BASE[c][k] for c in course])
        skills[k] = np.clip(base + 9 * ability + 6 * diligence + rng.normal(0, 9, n), 0, 100)
    mock = np.clip(35 + 0.35 * skills["communication"] + 0.2 * assessment + rng.normal(0, 8, n), 10, 100)
    resume = np.clip(50 + 8 * diligence + 5 * ability + rng.normal(0, 10, n), 15, 100)
    certs = rng.poisson(np.clip(0.8 + 0.5 * diligence + 0.3 * ability, 0.1, 4))

    df = pd.DataFrame({
        "student_id": [f"ACD-{i + 1:04d}" for i in range(n)],
        "name": [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(n)],
        "course": course, "cohort": cohort,
        "attendance_pct": attendance.round(1), "avg_assessment_score": assessment.round(1),
        "assignments_submitted_pct": assignments.round(1), "late_submissions": late,
        "projects_completed": projects, "project_quality_score": pq.round(1),
        "lms_logins_per_week": logins, "lms_hours_per_week": hours.round(1), "forum_posts": forum,
        "days_since_last_login": dsl,
        "mock_interview_score": mock.round(1), "resume_score": resume.round(1), "certifications": certs,
    })
    for i, col in enumerate(WEEK_COLS):
        df[col] = weeks[:, i].round(1)
    for k in SKILL_KEYS:
        df[f"skill_{k}"] = skills[k].round(1)
    df["email"] = [f"student{i + 1:04d}@acadeno.demo" for i in range(n)]

    eng = engineer(df)
    slope, act_mean = eng["activity_trend"].to_numpy(), eng["activity_mean"].to_numpy()

    # --- target 1: final course score (regression) ---
    final = (64 + 9 * ability + 3.5 * diligence + 0.12 * (attendance - 75) + 0.08 * (pq - 60) * (projects > 0)
             - 0.4 * late + 1.2 * np.minimum(slope, 0) + rng.normal(0, 4.5, n))
    df["final_score"] = np.clip(final, 20, 100).round(1)

    # --- target 2: engagement risk (classification, ~20% positive) ---
    z = (-0.06 * (attendance - 75) - 0.035 * (act_mean - 50) - 0.55 * slope + 0.07 * dsl
         - 0.03 * (assignments - 80) - 0.03 * (assessment - 65))
    lo, hi = -15.0, 15.0
    for _ in range(60):  # calibrate intercept so that mean probability ~= 0.20
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if _sigmoid(z + mid).mean() > 0.20 else (mid, hi)
    df["at_risk"] = (rng.random(n) < _sigmoid(z + (lo + hi) / 2)).astype(int)

    # --- target 3: historical placement outcome (used to validate / calibrate the readiness score) ---
    ready = []
    for _, r in df.iterrows():
        sk = {k: r[f"skill_{k}"] for k in SKILL_KEYS}
        ready.append(readiness_score(r.to_dict(), sk, ROLES)["score"])
    ready = np.array(ready)
    df["placed"] = (rng.random(n) < _sigmoid(0.10 * (ready - 60) + 0.03 * (df["final_score"].to_numpy() - 60)
                                              + rng.normal(0, 0.8, n))).astype(int)
    return df


DICTIONARY = [
    ("student_id", "text", "Synthetic unique student identifier (ACD-0001...)"),
    ("name / email", "text", "Fake name and demo e-mail (no real personal data)"),
    ("course", "category", "Data Science & AI, Data Analytics, Full Stack Development, AI & GenAI Engineering"),
    ("cohort", "category", "Batch the student belongs to"),
    ("attendance_pct", "float 0-100", "Share of live sessions attended"),
    ("avg_assessment_score", "float 0-100", "Mean score across quizzes and module tests"),
    ("assignments_submitted_pct", "float 0-100", "Share of assignments submitted"),
    ("late_submissions", "int", "Count of late assignment submissions"),
    ("projects_completed", "int 0-6", "Number of completed course projects"),
    ("project_quality_score", "float 0-100", "Mentor rating of project quality (0 if no project)"),
    ("lms_logins_per_week", "int", "Average LMS logins per week"),
    ("lms_hours_per_week", "float", "Average hours on LMS per week"),
    ("forum_posts", "int", "Doubt-forum posts / replies"),
    ("days_since_last_login", "int", "Days since the student last opened the LMS"),
    ("weekN_activity (N=1..8)", "float 0-100", "Composite LMS activity index for each of the last 8 weeks"),
    ("skill_<name> (14 columns)", "float 0-100", "Assessed proficiency per skill (python, sql, statistics, ...)"),
    ("mock_interview_score", "float 0-100", "Mean mock-interview rating"),
    ("resume_score", "float 0-100", "Mentor rating of resume / portfolio"),
    ("certifications", "int", "External certifications earned"),
    ("final_score", "float 20-100", "TARGET 1 - end-of-course score (regression label)"),
    ("at_risk", "0/1", "TARGET 2 - student later showed disengagement / dropout behaviour (classification label)"),
    ("placed", "0/1", "TARGET 3 - historical placement outcome, used only to validate the readiness score"),
    ("activity_mean / activity_trend / recent_drop / consistency", "float", "Engineered features from the 8 weekly activity values"),
]


def write_dictionary(path: Path = DATA_DIR / "data_dictionary.md"):
    lines = ["# Data dictionary - `students.csv`", "",
             "All data is **synthetic**. Generated by `python -m app.ml.generate_data`.", "",
             "| Column | Type | Description |", "|---|---|---|"]
    lines += [f"| `{c}` | {t} | {d} |" for c, t, d in DICTIONARY]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    DATA_DIR.mkdir(exist_ok=True)
    df = generate(a.n, a.seed)
    df.to_csv(DATA_DIR / "students.csv", index=False)
    write_dictionary()
    print(f"Wrote {len(df)} rows -> {DATA_DIR / 'students.csv'}  | at_risk rate={df.at_risk.mean():.2%} "
          f"placed rate={df.placed.mean():.2%}")


if __name__ == "__main__":
    main()
