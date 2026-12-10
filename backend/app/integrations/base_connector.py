from abc import ABC, abstractmethod
from typing import Dict, List


class ConnectorError(Exception):
    pass


class NotConfigured(ConnectorError):
    pass


class BaseConnector(ABC):
    name: str = "base"
    source_id: str = "CSV_IMPORT"      # provenance written to students.data_source
    mode: str = "csv"                  # csv | simulation | live
    description: str = ""

    @abstractmethod
    def test_connection(self) -> Dict:
        """Return {ok: bool, message: str}. Must not raise."""

    @abstractmethod
    def fetch_students(self) -> List[Dict]:
        """Return raw records in the LMS's own field names."""

    def status(self) -> Dict:
        try:
            t = self.test_connection()
        except Exception as e:  # noqa: BLE001
            t = {"ok": False, "message": str(e)}
        return {"name": self.name, "mode": self.mode, "source_id": self.source_id, "description": self.description, **t}
