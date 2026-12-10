"""Model training: candidate comparison -> selection by cross-validation -> hold-out evaluation -> export.

    python -m app.ml.train

Trains
  1. Performance model  (regression)      -> predicted final score
  2. Engagement-risk model (classification) -> probability of disengagement
  3. Student segmentation (K-Means, unsupervised)
  4. Readiness -> placement-probability calibration (1-D logistic regression)
"""
import json
import platform
import warnings
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import KMeans
from sklearn.ensemble import (GradientBoostingClassifier, GradientBoostingRegressor, RandomForestClassifier,
                              RandomForestRegressor)
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, mean_absolute_error,
                             precision_score, r2_score, recall_score, roc_auc_score, roc_curve)
from sklearn.model_selection import (RandomizedSearchCV, StratifiedKFold, KFold, cross_val_predict,
                                     cross_validate, train_test_split)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .career import readiness_score
from .catalog import ROLES, SKILL_KEYS
from .features import FEATURES, FEATURE_LABELS, engineer

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "data" / "students.csv"
MODEL_DIR = ROOT / "models_store"
BUNDLE_PATH = MODEL_DIR / "bundle.joblib"
METRICS_PATH = MODEL_DIR / "metrics.json"
SEED = 42
SEGMENT_FEATURES = ["attendance_pct", "avg_assessment_score", "activity_mean", "activity_trend",
                    "projects_completed", "skill_mean"]

try:  # optional, used if installed
    from xgboost import XGBClassifier, XGBRegressor
except Exception:  # pragma: no cover
    XGBClassifier = XGBRegressor = None


def _pipe(model):
    return Pipeline([("scale", StandardScaler()), ("model", model)])


def regression_candidates():
    c = {
        "Ridge Regression": _pipe(Ridge(alpha=3.0)),
        "Random Forest": _pipe(RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=SEED, n_jobs=-1)),
        "Gradient Boosting": _pipe(GradientBoostingRegressor(random_state=SEED)),
    }
    if XGBRegressor:
        c["XGBoost"] = _pipe(XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8, random_state=SEED))
    return c


def classification_candidates():
    c = {
        "Logistic Regression": _pipe(LogisticRegression(max_iter=2000)),
        "Random Forest": _pipe(RandomForestClassifier(n_estimators=300, min_samples_leaf=3, random_state=SEED, n_jobs=-1)),
        "Gradient Boosting": _pipe(GradientBoostingClassifier(random_state=SEED)),
    }
    if XGBClassifier:
        c["XGBoost"] = _pipe(XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8,
                                           eval_metric="logloss", random_state=SEED))
    return c


def _tune_gb(pipe, X, y, scoring, cv, regression):
    grid = {"model__n_estimators": [100, 200, 300], "model__max_depth": [2, 3, 4],
            "model__learning_rate": [0.03, 0.05, 0.1], "model__subsample": [0.7, 0.85, 1.0]}
    s = RandomizedSearchCV(pipe, grid, n_iter=8, scoring=scoring, cv=cv, random_state=SEED, n_jobs=1)
    s.fit(X, y)
    return s.best_estimator_


def load_frame(path: Path = DATA_PATH) -> pd.DataFrame:
    df = pd.read_csv(path)
    df = engineer(df)
    df["skill_mean"] = df[[f"skill_{k}" for k in SKILL_KEYS]].mean(axis=1)
    return df


def _round(d, n=4):
    return {k: (round(float(v), n) if isinstance(v, (int, float, np.floating)) else v) for k, v in d.items()}


def train_all(df: pd.DataFrame):
    metrics = {"trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "n_students": int(len(df)), "n_features": len(FEATURES), "features": FEATURES,
               "feature_labels": FEATURE_LABELS, "sklearn": sklearn.__version__, "python": platform.python_version()}
    X = df[FEATURES]

    # ------------------------------------------------------------------ 1. performance (regression)
    y = df["final_score"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=SEED)
    cv = KFold(5, shuffle=True, random_state=SEED)
    cands, rows = regression_candidates(), []
    cands["Gradient Boosting (tuned)"] = _tune_gb(_pipe(GradientBoostingRegressor(random_state=SEED)), Xtr, ytr,
                                                  "neg_root_mean_squared_error", cv, True)
    for name, model in cands.items():
        r = cross_validate(model, Xtr, ytr, cv=cv, scoring=("neg_root_mean_squared_error", "r2", "neg_mean_absolute_error"))
        rows.append({"model": name, "cv_rmse": -r["test_neg_root_mean_squared_error"].mean(),
                     "cv_mae": -r["test_neg_mean_absolute_error"].mean(), "cv_r2": r["test_r2"].mean()})
    rows.sort(key=lambda r: r["cv_rmse"])
    best_reg = rows[0]["model"]
    est = cands[best_reg].fit(Xtr, ytr)
    pred = est.predict(Xte)
    rmse = float(np.sqrt(np.mean((pred - yte) ** 2)))
    imp = permutation_importance(est, Xte, yte, n_repeats=10, random_state=SEED, scoring="neg_root_mean_squared_error")
    metrics["performance"] = {
        "task": "Predict final course score (0-100)", "selected": best_reg,
        "candidates": [_round(r) for r in rows],
        "holdout": _round({"rmse": rmse, "mae": mean_absolute_error(yte, pred), "r2": r2_score(yte, pred)}),
        "baseline_rmse": round(float(np.sqrt(np.mean((ytr.mean() - yte) ** 2))), 4),
        "importance": sorted([{"feature": f, "label": FEATURE_LABELS[f], "importance": round(float(v), 4)}
                              for f, v in zip(FEATURES, imp.importances_mean)], key=lambda d: -d["importance"]),
        "scatter": [{"actual": round(float(a), 1), "predicted": round(float(p), 1)} for a, p in list(zip(yte, pred))[:150]],
    }
    perf_final = cands[best_reg].fit(X, y)  # deploy: refit on all data

    # ------------------------------------------------------------------ 2. engagement risk (classification)
    y = df["at_risk"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=SEED, stratify=y)
    cv = StratifiedKFold(5, shuffle=True, random_state=SEED)
    cands, rows = classification_candidates(), []
    cands["Gradient Boosting (tuned)"] = _tune_gb(_pipe(GradientBoostingClassifier(random_state=SEED)), Xtr, ytr,
                                                  "roc_auc", cv, False)
    for name, model in cands.items():
        r = cross_validate(model, Xtr, ytr, cv=cv, scoring=("roc_auc", "average_precision", "f1", "recall"))
        rows.append({"model": name, "cv_roc_auc": r["test_roc_auc"].mean(), "cv_pr_auc": r["test_average_precision"].mean(),
                     "cv_f1": r["test_f1"].mean(), "cv_recall": r["test_recall"].mean()})
    rows.sort(key=lambda r: -r["cv_roc_auc"])
    best_clf = rows[0]["model"]
    # decision threshold: maximise F2 (recall matters more than precision for an early-warning system)
    oof = cross_val_predict(cands[best_clf], Xtr, ytr, cv=cv, method="predict_proba")[:, 1]
    grid = np.linspace(0.1, 0.9, 81)
    f2 = [(1 + 4) * precision_score(ytr, oof >= t, zero_division=0) * recall_score(ytr, oof >= t) /
          max(4 * precision_score(ytr, oof >= t, zero_division=0) + recall_score(ytr, oof >= t), 1e-9) for t in grid]
    threshold = float(grid[int(np.argmax(f2))])
    est = cands[best_clf].fit(Xtr, ytr)
    proba = est.predict_proba(Xte)[:, 1]
    label = (proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(yte, label).ravel()
    imp = permutation_importance(est, Xte, yte, n_repeats=10, random_state=SEED, scoring="roc_auc")
    fpr, tpr, _ = roc_curve(yte, proba)
    idx = np.linspace(0, len(fpr) - 1, min(40, len(fpr))).astype(int)
    metrics["risk"] = {
        "task": "Predict engagement risk (disengagement) - binary", "selected": best_clf,
        "positive_rate": round(float(y.mean()), 4), "threshold": round(threshold, 3),
        "candidates": [_round(r) for r in rows],
        "holdout": _round({"roc_auc": roc_auc_score(yte, proba), "pr_auc": average_precision_score(yte, proba),
                           "precision": precision_score(yte, label, zero_division=0), "recall": recall_score(yte, label),
                           "f1": f1_score(yte, label)}),
        "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "roc": [{"fpr": round(float(fpr[i]), 3), "tpr": round(float(tpr[i]), 3)} for i in idx],
        "importance": sorted([{"feature": f, "label": FEATURE_LABELS[f], "importance": round(float(v), 4)}
                              for f, v in zip(FEATURES, imp.importances_mean)], key=lambda d: -d["importance"]),
    }
    risk_final = cands[best_clf].fit(X, y)

    # ------------------------------------------------------------------ 3. segmentation (K-Means)
    scaler = StandardScaler().fit(df[SEGMENT_FEATURES])
    Z = scaler.transform(df[SEGMENT_FEATURES])
    km = KMeans(n_clusters=4, n_init=20, random_state=SEED).fit(Z)
    centers = pd.DataFrame(km.cluster_centers_, columns=SEGMENT_FEATURES)
    composite = centers[["attendance_pct", "avg_assessment_score", "activity_mean", "projects_completed", "skill_mean"]].mean(axis=1)
    names = {}
    order = composite.sort_values().index.tolist()
    names[order[-1]], names[order[0]] = "High performers", "Needs intensive support"
    rest = order[1:-1]
    fade = min(rest, key=lambda i: centers.loc[i, "activity_trend"])
    names[fade] = "Fading engagement"
    for i in rest:
        names.setdefault(i, "Steady learners")
    seg = km.labels_
    metrics["segments"] = [{"segment": names[i], "size": int((seg == i).sum()),
                            "avg_final_score": round(float(df.loc[seg == i, "final_score"].mean()), 1),
                            "at_risk_rate": round(float(df.loc[seg == i, "at_risk"].mean()), 3)} for i in range(4)]

    # ------------------------------------------------------------------ 4. readiness -> placement probability
    ready = np.array([readiness_score(r.to_dict(), {k: r[f"skill_{k}"] for k in SKILL_KEYS}, ROLES)["score"]
                      for _, r in df.iterrows()])
    cal = LogisticRegression().fit(ready.reshape(-1, 1), df["placed"])
    metrics["placement"] = {
        "task": "Validate the transparent readiness score against historical placement outcomes",
        "roc_auc": round(float(roc_auc_score(df["placed"], ready)), 4),
        "calibration": {"coef": round(float(cal.coef_[0][0]), 4), "intercept": round(float(cal.intercept_[0]), 4)},
        "placed_rate_by_band": {
            band: round(float(df["placed"][(ready >= lo) & (ready < hi)].mean()), 3)
            for band, lo, hi in [("Early stage", 0, 40), ("Developing", 40, 60), ("Almost ready", 60, 75), ("Placement ready", 75, 101)]
            if ((ready >= lo) & (ready < hi)).any()},
    }

    bundle = {"perf": perf_final, "risk": risk_final, "risk_threshold": threshold,
              "seg": {"scaler": scaler, "kmeans": km, "names": names},
              "placement_cal": cal, "medians": X.median().to_dict(), "sklearn": sklearn.__version__,
              "version": datetime.now(timezone.utc).strftime("%Y.%m.%d")}
    return bundle, metrics


def main():
    if not DATA_PATH.exists():
        from .generate_data import main as gen
        gen()
    df = load_frame()
    bundle, metrics = train_all(df)
    MODEL_DIR.mkdir(exist_ok=True)
    joblib.dump(bundle, BUNDLE_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    p, r = metrics["performance"], metrics["risk"]
    print(f"Performance -> {p['selected']}: R2={p['holdout']['r2']}  MAE={p['holdout']['mae']}  RMSE={p['holdout']['rmse']}")
    print(f"Risk        -> {r['selected']}: AUC={r['holdout']['roc_auc']}  recall={r['holdout']['recall']}  "
          f"precision={r['holdout']['precision']} (threshold {r['threshold']})")
    print(f"Placement   -> readiness AUC vs outcome = {metrics['placement']['roc_auc']}")
    print(f"Saved -> {BUNDLE_PATH}")


if __name__ == "__main__":
    main()
