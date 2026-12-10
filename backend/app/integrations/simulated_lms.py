"""A deterministic LMS SIMULATOR for demos and tests. Everything it returns is invented and labelled SIMULATED_LMS."""
import random
from datetime import date, timedelta
from typing import Dict, List

from .base_connector import BaseConnector

FIRST = ["Aiden", "Mira", "Kabir", "Elise", "Rohan", "Sana", "Theo", "Isha", "Caleb", "Nisha", "Owen", "Priya", "Leo", "Amelia", "Faizan"]
LAST = ["Parker", "Rivera", "Bennett", "Nguyen", "Foster", "Hughes", "Clarke", "Murray", "Weber", "Santos"]


COURSES = ["Data Science & AI", "Data Analytics", "AI & GenAI Engineering", "Full Stack Development"]


class SimulatedLMS(BaseConnector):
    name, source_id, mode = "Simulated LMS", "SIMULATED_LMS", "simulation"
    description = "Generates sample LMS records so the sync pipeline can be demonstrated. NOT connected to a real LMS."

    def __init__(self, n: int = 40, seed: int = 7, batch: str = "LMS Cohort"):
        self.n, self.seed, self.batch = n, seed, batch

    def test_connection(self):
        return {"ok": True, "message": "Simulation mode - not connected to a real LMS."}

    def fetch_students(self) -> List[Dict]:
        rng = random.Random(self.seed)
        out = []
        for i in range(self.n):
            ability = rng.betavariate(5, 3)
            def sc(w=0.0, noise=12):
                return round(min(100, max(0, 100 * ability + w + rng.gauss(0, noise))), 1)
            total = rng.choice([10, 12, 15])
            rec = {"external_id": f"LMS-{i + 1:04d}", "full_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                   "email": f"sim.student{i + 1:04d}@lms-sim.example", "batch": self.batch, "course": rng.choice(COURSES),
                   "attendance_pct": sc(5, 8), "avg_grade": sc(0, 10), "quiz_avg": sc(-3, 12),
                   "assignments_assigned": total, "assignments_done": max(0, min(total, round(total * ability + rng.gauss(0, 1.5)))),
                   "logins_30d": max(0, int(40 * ability + rng.gauss(0, 6))), "events_30d": max(0, int(300 * ability + rng.gauss(0, 40))),
                   "aptitude": sc(0, 14), "coding": sc(-5, 16), "communication": sc(3, 14)}
            for k in rng.sample(["aptitude", "coding", "communication", "quiz_avg"], rng.choice([0, 0, 1])):
                rec[k] = ""  # some LMS exports have gaps -> must stay unknown, not 0
            rec["_ability"] = ability
            out.append(rec)
        return out

    def weekly_history(self, records: List[Dict], weeks: int = 8) -> Dict[str, List[Dict]]:
        """Simulated weekly attendance/engagement per external_id (oldest first)."""
        rng = random.Random(self.seed + 1)
        monday = date.today() - timedelta(days=date.today().weekday())
        hist = {}
        for r in records:
            a = r["_ability"]
            trend = rng.uniform(-0.25, 0.15)
            rows = []
            for w in range(weeks):
                f = 1 + trend * (w - weeks + 1) / weeks
                rows.append({"week_start": monday - timedelta(weeks=weeks - 1 - w),
                             "attendance_pct": round(min(100, max(0, 100 * a * f + rng.gauss(0, 6))), 1),
                             "logins": max(0, int(10 * a * f + rng.gauss(0, 1.5))),
                             "activity_count": max(0, int(75 * a * f + rng.gauss(0, 10)))})
            hist[r["external_id"]] = rows
        return hist
