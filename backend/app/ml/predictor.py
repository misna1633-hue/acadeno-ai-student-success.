"""Runtime inference: loads (or retrains) the model bundle and serves predictions + explanations."""
import json
import logging
from typing import Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
import sklearn

from . import train as T
from .catalog import SKILL_KEYS
from .features import BASE_COLS, FEATURES, FEATURE_LABELS, WEEK_COLS, engineer

log = logging.getLogger("predictor")

RISK_HIGH = 0.60


def risk_level(p: float, medium_from: float = 0.30) -> str:
    """high >= 60%; medium starts at the recall-optimised decision threshold learned in training."""
    return "high" if p >= RISK_HIGH else "medium" if p >= medium_from else "low"


def to_frame(rows: List[dict]) -> pd.DataFrame:
    """rows: dicts that contain BASE_COLS, WEEK_COLS and optionally skill_* columns."""
    df = pd.DataFrame(rows)
    df = engineer(df)
    sk = [f"skill_{k}" for k in SKILL_KEYS if f"skill_{k}" in df.columns]
    df["skill_mean"] = df[sk].mean(axis=1) if sk else 50.0
    return df


class Predictor:
    def __init__(self, bundle: dict, metrics: dict):
        self.b, self.metrics = bundle, metrics
        self.threshold = bundle["risk_threshold"]
        self.medium_from = float(min(max(self.threshold, 0.2), 0.5))
        self.version = bundle["version"]
        self.medians = bundle["medians"]

    # ---- loading -------------------------------------------------------------------------------
    @classmethod
    def load(cls, force_retrain: bool = False) -> "Predictor":
        bundle = None
        if not force_retrain and T.BUNDLE_PATH.exists() and T.METRICS_PATH.exists():
            try:
                bundle = joblib.load(T.BUNDLE_PATH)
                if bundle.get("sklearn") != sklearn.__version__:
                    log.warning("scikit-learn version changed (%s -> %s): retraining models",
                                bundle.get("sklearn"), sklearn.__version__)
                    bundle = None
            except Exception as exc:  # corrupt / incompatible pickle
                log.warning("Could not load model bundle (%s): retraining", exc)
        if bundle is None:
            log.info("Training models from %s ...", T.DATA_PATH)
            T.main()
            bundle = joblib.load(T.BUNDLE_PATH)
        metrics = json.loads(T.METRICS_PATH.read_text(encoding="utf-8"))
        return cls(bundle, metrics)

    # ---- batch prediction ----------------------------------------------------------------------
    def predict_frame(self, df: pd.DataFrame) -> pd.DataFrame:
        X = df[FEATURES]
        out = pd.DataFrame(index=df.index)
        out["predicted_score"] = np.clip(self.b["perf"].predict(X), 0, 100).round(1)
        out["risk_prob"] = self.b["risk"].predict_proba(X)[:, 1].round(4)
        out["risk_level"] = [risk_level(p, self.medium_from) for p in out["risk_prob"]]
        seg = self.b["seg"]
        sdf = df.copy()
        Z = seg["scaler"].transform(sdf[T.SEGMENT_FEATURES])
        out["segment"] = [seg["names"][int(i)] for i in seg["kmeans"].predict(Z)]
        return out

    def predict_rows(self, rows: List[dict]) -> List[dict]:
        df = to_frame(rows)
        return self.predict_frame(df).to_dict("records")

    def placement_probability(self, readiness: float) -> float:
        return round(float(self.b["placement_cal"].predict_proba([[readiness]])[0, 1]), 3)

    # ---- explanations (model-agnostic, occlusion vs. cohort median) ----------------------------
    def explain(self, row: dict, top: int = 5) -> dict:
        df = to_frame([row])
        base_p = float(self.b["risk"].predict_proba(df[FEATURES])[0, 1])
        base_s = float(self.b["perf"].predict(df[FEATURES])[0])
        risk_d, perf_d = [], []
        for f in FEATURES:
            alt = df.copy()
            alt[f] = self.medians[f]
            dp = base_p - float(self.b["risk"].predict_proba(alt[FEATURES])[0, 1])
            ds = base_s - float(self.b["perf"].predict(alt[FEATURES])[0])
            item = {"feature": f, "label": FEATURE_LABELS[f], "value": round(float(df[f].iloc[0]), 2),
                    "cohort_median": round(float(self.medians[f]), 2)}
            risk_d.append({**item, "impact": round(dp, 4), "direction": "raises risk" if dp > 0 else "lowers risk"})
            perf_d.append({**item, "impact": round(ds, 2), "direction": "raises score" if ds > 0 else "lowers score"})
        key = lambda d: -abs(d["impact"])
        return {"risk_drivers": sorted(risk_d, key=key)[:top], "performance_drivers": sorted(perf_d, key=key)[:top]}

    # ---- what-if simulator -----------------------------------------------------------------------
    def what_if(self, row: dict, changes: Dict[str, float]) -> dict:
        allowed = set(BASE_COLS)
        new = dict(row)
        for k, v in changes.items():
            if k in allowed:
                new[k] = float(v)
        # a student who logs in more recently also looks more active in the latest weeks
        if "days_since_last_login" in changes or "lms_hours_per_week" in changes:
            delta = (row["days_since_last_login"] - new["days_since_last_login"]) * 1.5 \
                    + (new["lms_hours_per_week"] - row["lms_hours_per_week"]) * 2
            for c in WEEK_COLS[-3:]:
                new[c] = float(np.clip(row[c] + delta, 0, 100))
        before, after = self.predict_rows([row])[0], self.predict_rows([new])[0]
        return {"before": before, "after": after,
                "delta_score": round(after["predicted_score"] - before["predicted_score"], 1),
                "delta_risk": round(after["risk_prob"] - before["risk_prob"], 4), "applied": new}
