"""Muhurat activity / request validation (routes/routes_panchang.py, services/muhurth_engine.py).

Unknown or unsafe activities and malformed fields are rejected with HTTP 400
before any calculation; the supported activities behave as before.
No database or network.
"""
import os
import unittest

from flask import Flask

import services.muhurth_engine as engine
from routes.routes_panchang import routes_panchang

LKO = {"latitude": 26.8467, "longitude": 80.9462}
ACTIVITIES = ("agreement_signing", "annaprashan", "bhoomi_pujan", "business", "childbirth", "engagement", "gold", "grah_pravesh", "karnavedha", "marriage", "mundan", "naamkaran", "newborn_homecoming", "property", "travel", "upanayan", "vehicle")


class ActivityNormalizationTests(unittest.TestCase):
    def test_supported_activities_are_the_shipped_rule_files(self):
        self.assertEqual(engine.SUPPORTED_ACTIVITIES, ACTIVITIES)

    def test_existing_aliases_still_resolve(self):
        self.assertEqual(engine.normalize_activity("grah-pravesh"), "grah_pravesh")
        self.assertEqual(engine.normalize_activity("grah pravesh"), "grah_pravesh")
        for a in ACTIVITIES:
            self.assertEqual(engine.normalize_activity(a), a)

    def test_unknown_unsafe_and_non_string_activities_are_rejected(self):
        for bad in ("wedding", "", "../rules/marriage", "..\\rules\\marriage", "../data/ekadashi/ekadashi_2026",
                    "/etc/passwd", "marriage.json", "rules/marriage", None, ["marriage"], 7):
            with self.subTest(bad=bad):
                self.assertIsNone(engine.normalize_activity(bad))
                with self.assertRaises(engine.UnsupportedActivityError):
                    engine._load_rules(bad)


class MuhuratRouteValidationTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(routes_panchang)
        self.client = app.test_client()

    def post(self, endpoint, body):
        r = self.client.post(f"/api/muhurth/{endpoint}", json=body)
        return r.status_code, r.get_json()

    def test_missing_activity_keeps_its_message(self):
        for ep, extra in (("list", {}), ("month", {"month": 12, "year": 2026})):
            self.assertEqual(self.post(ep, {**LKO, **extra}), (400, {"error": "Missing 'activity' field"}))

    def test_unsupported_activity_is_400_without_server_paths(self):
        for ep, extra in (("list", {"days": 2}), ("month", {"month": 12, "year": 2026})):
            for bad in ("wedding", "../rules/marriage", "../data/ekadashi/ekadashi_2026", ["marriage"]):
                with self.subTest(ep=ep, bad=bad):
                    status, body = self.post(ep, {"activity": bad, **LKO, **extra})
                    self.assertEqual(status, 400)
                    self.assertEqual(body["error"], "Unsupported activity")
                    self.assertEqual(body["supported_activities"], list(ACTIVITIES))
                    self.assertNotIn(os.sep + "rules", str(body))

    def test_malformed_fields_are_400_not_500(self):
        cases = (
            ("list", {"activity": "marriage"}),
            ("list", {"activity": "marriage", "latitude": "x", "longitude": 80.9}),
            ("list", {"activity": "marriage", **LKO, "days": "many"}),
            ("month", {"activity": "marriage", **LKO}),
            ("month", {"activity": "marriage", **LKO, "month": 13, "year": 2026}),
            ("month", {"activity": "marriage", **LKO, "month": "dec", "year": 2026}),
            ("month", {"activity": "marriage", "month": 12, "year": 2026}),
        )
        for ep, body in cases:
            with self.subTest(ep=ep, body=body):
                status, out = self.post(ep, body)
                self.assertEqual(status, 400)
                self.assertIn("error", out)

    def test_griha_pravesh_aliases_get_the_same_kharmas_advisory(self):
        # December 2026 overlaps Kharmas; the advisory is awareness-only metadata.
        body = {**LKO, "month": 12, "year": 2026, "language": "hi"}
        _, canonical = self.post("month", {"activity": "grah_pravesh", **body})
        self.assertIn("kharmas_awareness", canonical)
        for alias in ("grah-pravesh", "grah pravesh"):
            with self.subTest(alias=alias):
                status, out = self.post("month", {"activity": alias, **body})
                self.assertEqual(status, 200)
                self.assertEqual(out["activity"], alias)                     # request echo unchanged
                self.assertEqual(out["kharmas_awareness"], canonical["kharmas_awareness"])
                self.assertEqual(out["results"], canonical["results"])
                status, out = self.post("list", {"activity": alias, **LKO, "days": 20})
                self.assertEqual(status, 200)
                self.assertIn("kharmas_awareness", out)
        # Activities without a Kharmas policy stay unannotated.
        _, vehicle = self.post("month", {"activity": "vehicle", **body})
        self.assertNotIn("kharmas_awareness", vehicle)

    def test_child_birth_and_vehicle_funnels_still_work(self):
        for activity in ("childbirth", "vehicle", "grah-pravesh"):
            with self.subTest(activity=activity):
                status, body = self.post("month", {"activity": activity, **LKO, "month": 1, "year": 2027, "language": "hi"})
                self.assertEqual(status, 200)
                self.assertEqual(body["activity"], activity)
                self.assertTrue(body["results"])
                status, body = self.post("list", {"activity": activity, **LKO, "days": 10, "top_k": 3})
                self.assertEqual(status, 200)
                self.assertEqual(len(body["results"]), 3)


if __name__ == "__main__":
    unittest.main()
