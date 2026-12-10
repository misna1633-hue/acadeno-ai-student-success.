from typing import Dict, List

from .base_connector import BaseConnector, NotConfigured


class RealLmsConnector(BaseConnector):
    """PLACEHOLDER. No real LMS is supported yet.

    To build one: implement `test_connection` and `fetch_students` against the LMS API (Moodle web services, Canvas REST, ...),
    return records in a documented field set and register a `field_map` in `data_mapping.py`. Credentials must come from
    environment variables, never from source code. This class deliberately refuses to run.
    """
    name, source_id, mode = "Real LMS", "REAL_LMS", "live"
    description = "Not implemented. Planned future connector."

    def test_connection(self) -> Dict:
        return {"ok": False, "message": "Not configured - no real LMS connector has been built."}

    def fetch_students(self) -> List[Dict]:
        raise NotConfigured("A real LMS connector is not implemented.")
