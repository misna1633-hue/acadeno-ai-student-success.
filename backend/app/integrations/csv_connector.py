from typing import Dict, List

from ..ml import common_import as ci
from .base_connector import BaseConnector


class CsvConnector(BaseConnector):
    name, source_id, mode = "CSV upload", "CSV_IMPORT", "csv"
    description = "Manual CSV files uploaded through the Data Import wizard."

    def __init__(self, csv_text: str = ""):
        self.csv_text = csv_text

    def test_connection(self) -> Dict:
        return {"ok": True, "message": "Always available."}

    def fetch_students(self) -> List[Dict]:
        return ci.parse(self.csv_text).to_dict("records") if self.csv_text else []
