"""Exploratory data analysis + model evaluation charts -> docs/eda/*.png and docs/EDA_REPORT.md

    python -m app.ml.eda
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import train as T
from .features import FEATURE_LABELS, WEEK_COLS

OUT = Path(__file__).resolve().parents[3] / "docs"
IMG = OUT / "eda"
INK, TEAL, AMBER, PLUM = "#1d2b36", "#0f6b73", "#e0a030", "#b3365b"
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 10, "axes.titleweight": "bold"})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(IMG / name, dpi=130)
    plt.close(fig)


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    df = T.load_frame()
    m = json.loads(T.METRICS_PATH.read_text()) if T.METRICS_PATH.exists() else None

    # 1 distributions
    fig, ax = plt.subplots(1, 3, figsize=(12, 3.4))
    for a, c, col in zip(ax, ["final_score", "attendance_pct", "avg_assessment_score"], [TEAL, AMBER, PLUM]):
        a.hist(df[c], bins=25, color=col, alpha=.85); a.set_title(FEATURE_LABELS.get(c, "Final score"))
    save(fig, "01_distributions.png")

    # 2 correlation heatmap
    cols = ["final_score", "attendance_pct", "avg_assessment_score", "assignments_submitted_pct", "project_quality_score",
            "lms_hours_per_week", "activity_mean", "activity_trend", "days_since_last_login", "late_submissions", "at_risk"]
    corr = df[cols].corr()
    fig, a = plt.subplots(figsize=(8, 6.4))
    im = a.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    a.set_xticks(range(len(cols))); a.set_xticklabels([c[:14] for c in cols], rotation=60, ha="right")
    a.set_yticks(range(len(cols))); a.set_yticklabels([c[:14] for c in cols])
    fig.colorbar(im, ax=a, shrink=.8); a.set_title("Correlation matrix")
    save(fig, "02_correlation.png")

    # 3 attendance vs final score
    fig, a = plt.subplots(figsize=(6.5, 4.5))
    for v, col, lab in [(0, TEAL, "not at risk"), (1, PLUM, "at risk")]:
        s = df[df.at_risk == v]; a.scatter(s.attendance_pct, s.final_score, s=14, alpha=.6, color=col, label=lab)
    a.set_xlabel("Attendance %"); a.set_ylabel("Final score"); a.legend(); a.set_title("Attendance vs final score")
    save(fig, "03_attendance_vs_score.png")

    # 4 weekly activity by risk
    fig, a = plt.subplots(figsize=(6.5, 4))
    for v, col, lab in [(0, TEAL, "not at risk"), (1, PLUM, "at risk")]:
        a.plot(range(1, 9), df[df.at_risk == v][WEEK_COLS].mean(), marker="o", color=col, label=lab)
    a.set_xlabel("Week"); a.set_ylabel("Mean LMS activity index"); a.legend(); a.set_title("Engagement trajectory")
    save(fig, "04_weekly_activity.png")

    # 5 risk rate by attendance band and course
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    band = pd.cut(df.attendance_pct, [0, 60, 70, 80, 90, 100])
    df.groupby(band, observed=True).at_risk.mean().mul(100).plot.bar(ax=ax[0], color=PLUM)
    ax[0].set_title("At-risk rate (%) by attendance band"); ax[0].set_xlabel("")
    df.groupby("course").at_risk.mean().mul(100).plot.barh(ax=ax[1], color=AMBER); ax[1].set_title("At-risk rate (%) by course"); ax[1].set_ylabel("")
    save(fig, "05_risk_rates.png")

    if m:
        # 6 model comparison
        fig, ax = plt.subplots(1, 2, figsize=(11, 3.6))
        p = pd.DataFrame(m["performance"]["candidates"]).set_index("model")["cv_rmse"]
        p.plot.barh(ax=ax[0], color=TEAL); ax[0].set_title("Performance models - CV RMSE (lower is better)"); ax[0].set_ylabel("")
        r = pd.DataFrame(m["risk"]["candidates"]).set_index("model")["cv_roc_auc"]
        r.plot.barh(ax=ax[1], color=PLUM); ax[1].set_xlim(0.8, 1); ax[1].set_title("Risk models - CV ROC-AUC (higher is better)"); ax[1].set_ylabel("")
        save(fig, "06_model_comparison.png")

        # 7 importance
        fig, ax = plt.subplots(1, 2, figsize=(11, 4))
        for a, k, col, t in [(ax[0], "performance", TEAL, "Score model"), (ax[1], "risk", PLUM, "Risk model")]:
            imp = pd.DataFrame(m[k]["importance"]).head(8).iloc[::-1]
            a.barh(imp.label, imp.importance, color=col); a.set_title(f"Permutation importance - {t}")
        save(fig, "07_feature_importance.png")

        # 8 ROC + predicted vs actual
        fig, ax = plt.subplots(1, 2, figsize=(10.5, 4))
        roc = pd.DataFrame(m["risk"]["roc"]); ax[0].plot(roc.fpr, roc.tpr, color=PLUM, lw=2); ax[0].plot([0, 1], [0, 1], "--", color="grey")
        ax[0].set_title(f"ROC curve (AUC {m['risk']['holdout']['roc_auc']})"); ax[0].set_xlabel("False positive rate"); ax[0].set_ylabel("True positive rate")
        sc = pd.DataFrame(m["performance"]["scatter"]); ax[1].scatter(sc.actual, sc.predicted, s=14, color=TEAL, alpha=.7)
        lo, hi = sc.actual.min(), sc.actual.max(); ax[1].plot([lo, hi], [lo, hi], "--", color="grey")
        ax[1].set_title(f"Predicted vs actual (R2 {m['performance']['holdout']['r2']})"); ax[1].set_xlabel("Actual"); ax[1].set_ylabel("Predicted")
        save(fig, "08_roc_and_fit.png")

        # 9 readiness validation
        fig, a = plt.subplots(figsize=(6, 3.6))
        pb = m["placement"]["placed_rate_by_band"]; a.bar(list(pb), [v * 100 for v in pb.values()], color=AMBER)
        a.set_title("Historical placement rate by readiness band (%)"); plt.setp(a.get_xticklabels(), rotation=15)
        save(fig, "09_readiness_validation.png")

    corr_t = df[cols].corr()["final_score"].drop("final_score").sort_values(key=abs, ascending=False)
    lines = ["# EDA report (auto-generated)", "", f"Dataset: **{len(df)} students**, {df.course.nunique()} courses, "
             f"{df.cohort.nunique()} cohorts. At-risk rate **{df.at_risk.mean():.1%}**, placement rate **{df.placed.mean():.1%}**.", "",
             "## Key findings", ""]
    lines += [f"- **{FEATURE_LABELS.get(k, k)}** correlates {v:+.2f} with final score." for k, v in corr_t.head(5).items()]
    low = df[df.attendance_pct < 65].at_risk.mean(); high = df[df.attendance_pct >= 85].at_risk.mean()
    lines += [f"- Students below 65% attendance are at risk **{low:.0%}** of the time vs **{high:.0%}** for 85%+ attendance.",
              f"- At-risk students' LMS activity falls from {df[df.at_risk == 1].week1_activity.mean():.0f} (week 1) to "
              f"{df[df.at_risk == 1].week8_activity.mean():.0f} (week 8); others stay near {df[df.at_risk == 0].week8_activity.mean():.0f}.",
              f"- Missing values: **{int(df.isna().sum().sum())}** (the synthetic data is complete; with real data add imputation inside the sklearn Pipeline).", "",
              "## Charts", ""] + [f"![{p.stem}](eda/{p.name})" for p in sorted(IMG.glob("*.png"))]
    (OUT / "EDA_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(list(IMG.glob('*.png')))} charts + {OUT / 'EDA_REPORT.md'}")


if __name__ == "__main__":
    main()
