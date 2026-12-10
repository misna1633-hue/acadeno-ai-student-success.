"""Retrain models and refresh cached predictions in the database.

    python scripts/retrain.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal  # noqa: E402
from app.ml import train  # noqa: E402
from app.ml.predictor import Predictor  # noqa: E402
from app.services import refresh_predictions  # noqa: E402

if __name__ == "__main__":
    train.main()
    with SessionLocal() as db:
        print("Refreshed", refresh_predictions(db, Predictor.load()), "students")
