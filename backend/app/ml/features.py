"""Feature engineering shared by training, the API and the what-if simulator."""
import numpy as np
import pandas as pd

WEEK_COLS = [f"week{i}_activity" for i in range(1, 9)]

BASE_COLS = [
    "attendance_pct", "avg_assessment_score", "assignments_submitted_pct", "late_submissions",
    "projects_completed", "project_quality_score", "lms_logins_per_week", "lms_hours_per_week",
    "forum_posts", "days_since_last_login",
]
ENGINEERED = ["activity_mean", "activity_trend", "recent_drop", "consistency"]
FEATURES = BASE_COLS + ENGINEERED

FEATURE_LABELS = {
    "attendance_pct": "Attendance",
    "avg_assessment_score": "Assessment average",
    "assignments_submitted_pct": "Assignments submitted",
    "late_submissions": "Late submissions",
    "projects_completed": "Projects completed",
    "project_quality_score": "Project quality",
    "lms_logins_per_week": "LMS logins / week",
    "lms_hours_per_week": "LMS hours / week",
    "forum_posts": "Forum posts",
    "days_since_last_login": "Days since last login",
    "activity_mean": "Average weekly activity",
    "activity_trend": "Activity trend (per week)",
    "recent_drop": "Recent drop vs. early weeks",
    "consistency": "Activity volatility",
}


def engineer(df: pd.DataFrame) -> pd.DataFrame:
    """Adds activity-based features computed from the 8 weekly activity columns."""
    out = df.copy()
    w = out[WEEK_COLS].to_numpy(dtype=float)
    x = np.arange(w.shape[1]) - (w.shape[1] - 1) / 2
    out["activity_mean"] = w.mean(axis=1)
    out["activity_trend"] = ((w - w.mean(axis=1, keepdims=True)) @ x) / (x ** 2).sum()
    first, last = w[:, :3].mean(axis=1), w[:, -3:].mean(axis=1)
    out["recent_drop"] = np.clip((last - first) / (first + 1e-6), -1.5, 1.5)
    out["consistency"] = w.std(axis=1)
    return out
