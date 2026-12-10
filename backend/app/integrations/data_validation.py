"""Validation of mapped records: reuses the CSV rules so every source obeys the same constraints."""
from typing import Dict, List

import pandas as pd

from ..ml import common_import as ci


def validate_records(rows: List[Dict]) -> Dict:
    df = pd.DataFrame(rows, columns=list(ci.FIELDS)).astype(object).where(lambda x: x.notna(), "").astype(str)
    mapping = {f: f for f in ci.FIELDS}
    return {"df": df, "mapping": mapping, **ci.validate_rows(df, mapping)}


def to_csv_text(rows: List[Dict]) -> str:
    return pd.DataFrame(rows, columns=list(ci.FIELDS)).to_csv(index=False)
