"""Αυτόματα τεστ του API. Εκτέλεση:  python -m unittest test_api -v"""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app import create_app


def future_date(weekday=None, offset=3):
    """Μελλοντική ημερομηνία (προαιρετικά σε συγκεκριμένη ημέρα εβδομάδας, 1=Δευτέρα)."""
    d = datetime.now(ZoneInfo("Europe/Athens")).date() + timedelta(days=offset)
    while weekday is not None and d.isoweekday() != weekday:
        d += timedelta(days=1)
    return d.isoformat()


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = create_app(Path(self.tmp.name) / "test.db").test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def payload(self, **changes):
        base = {"departure_id": 1, "travel_date": future_date(),
                "passenger_name": "Ελένη Δοκιμή", "email": "eleni@example.com"}
        base.update(changes)
        return base

    # --- Εργασία 1 ---
    def test_departures_found(self):
        r = self.client.get("/api/departures",
                            query_string={"from": "Καστοριά", "to": "Θεσσαλονίκη", "day": "5"})
        self.assertEqual(r.status_code, 200)
        times = [d["time"] for d in r.get_json()]
        self.assertEqual(times, ["06:00", "08:00", "11:00", "14:00", "16:00", "18:30"])

    def test_departures_without_day_returns_all(self):
        r = self.client.get("/api/departures",
                            query_string={"from": "Θεσσαλονίκη", "to": "Καστοριά"})
        self.assertEqual(len(r.get_json()), 7)

    def test_departures_errors(self):
        bad = [{}, {"from": "Καστοριά"}, {"from": "Καστοριά", "to": "Παρίσι"},
               {"from": "Καστοριά", "to": "Καστοριά"},
               {"from": "Καστοριά", "to": "Αθήνα", "day": "8"},
               {"from": "Καστοριά", "to": "Αθήνα", "day": "abc"}]
        for params in bad:
            with self.subTest(params=params):
                r = self.client.get("/api/departures", query_string=params)
                self.assertEqual(r.status_code, 400)
                self.assertIn("error", r.get_json())

    # --- Εργασία 2 ---
    def test_discounts(self):
        r = self.client.get("/api/discounts")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([d["percent"] for d in r.get_json()], [50, 25])

    # --- Εργασία 3 + δέσμευση ---
    def test_ticket_lifecycle(self):
        r = self.client.post("/api/tickets", json=self.payload(discount_category="student_seat"))
        self.assertEqual(r.status_code, 201)
        code = r.get_json()["code"]

        r = self.client.get(f"/api/tickets/{code}", query_string={"email": "ELENI@example.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "active")

        r = self.client.get(f"/api/tickets/{code}", query_string={"email": "other@example.com"})
        self.assertEqual(r.status_code, 404)

        r = self.client.delete(f"/api/tickets/{code}", query_string={"email": "other@example.com"})
        self.assertEqual(r.status_code, 404)

        r = self.client.delete(f"/api/tickets/{code}", query_string={"email": "eleni@example.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"code": code, "status": "cancelled"})

        r = self.client.delete(f"/api/tickets/{code}", query_string={"email": "eleni@example.com"})
        self.assertEqual(r.status_code, 409)

        r = self.client.get(f"/api/tickets/{code}", query_string={"email": "eleni@example.com"})
        self.assertEqual(r.get_json()["status"], "cancelled")

    def test_create_ticket_validation(self):
        sunday = future_date(weekday=7)
        cases = [
            ("κενό όνομα", self.payload(passenger_name="  "), 400),
            ("μακρύ όνομα", self.payload(passenger_name="Α" * 101), 400),
            ("λάθος email", self.payload(email="abc"), 400),
            ("ημερομηνία παρελθόντος", self.payload(travel_date="2020-01-01"), 400),
            ("ημερομηνία χωρίς μηδενικά", self.payload(travel_date="2027-1-4"), 400),
            ("δρομολόγιο δεν εκτελείται Κυριακή", self.payload(departure_id=3, travel_date=sunday), 400),
            ("departure_id ως κείμενο", self.payload(departure_id="1"), 400),
            ("departure_id ως boolean", self.payload(departure_id=True), 400),
            ("άγνωστη έκπτωση", self.payload(discount_category="nope"), 400),
            ("άγνωστο δρομολόγιο", self.payload(departure_id=999), 404),
        ]
        for name, body, expected in cases:
            with self.subTest(name):
                r = self.client.post("/api/tickets", json=body)
                self.assertEqual(r.status_code, expected)
                self.assertIn("error", r.get_json())

    def test_create_ticket_requires_json(self):
        r = self.client.post("/api/tickets", data="όχι json", content_type="text/plain")
        self.assertEqual(r.status_code, 400)

    def test_cancel_rules(self):
        r = self.client.delete("/api/tickets/TEST-ACTIVE-1")
        self.assertEqual(r.status_code, 400)  # λείπει email
        r = self.client.delete("/api/tickets/TEST-CANCELLED", query_string={"email": "eleni@example.com"})
        self.assertEqual(r.status_code, 409)  # ήδη ακυρωμένο
        r = self.client.delete("/api/tickets/TEST-PAST", query_string={"email": "nikos@example.com"})
        self.assertEqual(r.status_code, 409)  # έχει αναχωρήσει
        r = self.client.delete("/api/tickets/TEST-ACTIVE-1", query_string={"email": "maria@example.com"})
        self.assertEqual(r.status_code, 200)  # τα δεδομένα δοκιμής δεν λήγουν

    # --- Ασφάλεια ---
    def test_sql_injection_attempts(self):
        r = self.client.get("/api/departures",
                            query_string={"from": "Καστοριά' OR '1'='1", "to": "Αθήνα"})
        self.assertEqual(r.status_code, 400)
        r = self.client.get("/api/tickets/' OR 1=1 --", query_string={"email": "a@example.com"})
        self.assertEqual(r.status_code, 404)
        r = self.client.post("/api/tickets", json=self.payload(passenger_name="x'); DROP TABLE tickets;--"))
        self.assertEqual(r.status_code, 201)
        r = self.client.get("/api/tickets/TEST-ACTIVE-1", query_string={"email": "maria@example.com"})
        self.assertEqual(r.status_code, 200)  # ο πίνακας υπάρχει ακόμα

    def test_code_and_database_not_served(self):
        for path in ("/app.py", "/test_api.py", "/db/ktel.db", "/db/schema.sql",
                     "/db/init_db.py", "/%2e%2e/app.py", "/requirements.txt"):
            with self.subTest(path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_wrong_method_is_json(self):
        r = self.client.put("/api/tickets/TEST-ACTIVE-1")
        self.assertEqual(r.status_code, 405)
        self.assertIn("error", r.get_json())


if __name__ == "__main__":
    unittest.main()