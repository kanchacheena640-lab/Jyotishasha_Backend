"""Panchang, Muhurat and vrat answers for places outside India use the place's own day and clock."""
import time
import unittest

from flask import Flask

from routes.routes_ekadashi import ekadashi_bp
from routes.routes_events import routes_events
from routes.routes_panchang import routes_panchang
from services.place_time import localise_ist, place_tz

NY = {"latitude": 40.7128, "longitude": -74.0060}
DELHI = {"latitude": 28.6139, "longitude": 77.2090}
SYDNEY = {"latitude": -33.8688, "longitude": 151.2093}


class PlaceTimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = Flask(__name__)
        app.register_blueprint(routes_panchang)
        app.register_blueprint(ekadashi_bp)
        app.register_blueprint(routes_events, url_prefix="/api/events")
        cls.c = app.test_client()

    def post(self, path, body):
        r = self.c.post(path, json=body)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
        return r.get_json()

    def test_zone_of_a_place(self):
        self.assertIsNone(place_tz(28.61, 77.21))
        self.assertIsNone(place_tz(None, 1))
        self.assertIsNone(place_tz(200, 1))
        self.assertEqual(place_tz(40.7128, -74.006), "America/New_York")
        self.assertEqual(place_tz(27.7172, 85.324), "Asia/Kathmandu")

    def test_localise_only_touches_india_times(self):
        got = localise_ist({"a": ["2027-07-01T06:00:00+05:30", "2027-07-01", 3]}, "America/New_York")
        self.assertEqual(got, {"a": ["2027-06-30T20:30:00-04:00", "2027-07-01", 3]})

    def test_panchang_zone_comes_from_the_coordinates(self):
        auto = self.post("/api/panchang", {**NY, "date": "2027-01-15"})
        sent = self.post("/api/panchang", {**NY, "date": "2027-01-15", "timezone": "America/New_York"})
        self.assertEqual(auto, sent)
        self.assertEqual(auto["selected_date"]["timezone"], "America/New_York")
        # US Naval Observatory: New York 15-01-2027 sunrise 7:18, sunset 4:52 pm (+-2 min)
        self.assertIn(auto["selected_date"]["sunrise"], ("07:16", "07:17", "07:18", "07:19"))
        self.assertTrue(auto["selected_date"]["sunset"].startswith("16:5"))
        self.assertEqual(self.post("/api/panchang", {**DELHI, "date": "2027-01-15"})["selected_date"]["timezone"], "Asia/Kolkata")

    def test_panchang_says_the_offset_of_its_day(self):
        def offset(place, day):
            return self.post("/api/panchang", {**place, "date": day})["selected_date"]["utc_offset_minutes"]
        self.assertEqual([offset(NY, "2027-01-15"), offset(NY, "2027-07-15"), offset(DELHI, "2027-07-15")], [-300, -240, 330])

    def test_sun_and_moon_on_the_local_clock(self):
        sun = self.post("/api/panchang/sun", {**NY, "date": "2027-07-01"})["data"]
        self.assertTrue(sun["sunrise"].startswith("05:2"), sun)
        self.assertTrue(sun["sunset"].startswith("20:3"), sun)
        moon = self.post("/api/panchang/moon", {**NY, "date": "2027-07-01"})["data"]
        self.assertTrue(moon["moonrise"] and moon["moonset"])

    def test_muhurat_month_matches_that_citys_panchang(self):
        got = self.post("/api/muhurth/month", {**NY, "activity": "marriage", "month": 1, "year": 2027})
        self.assertTrue(got["results"])
        for row in got["results"][:4]:
            day = self.post("/api/panchang", {**NY, "date": row["date"]})["selected_date"]
            self.assertEqual((row["tithi"], row["nakshatra"]), (day["tithi"]["name"], day["nakshatra"]["name"]))
        text = str(got.get("kharmas_awareness"))
        self.assertIn("local time", text)
        self.assertNotIn("2027 IST", text)
        self.assertNotIn("AM IST", text)
        self.assertNotIn("PM IST", text)
        # The request after it is an Indian one again.
        india = self.post("/api/muhurth/month", {**DELHI, "activity": "marriage", "month": 1, "year": 2027})
        self.assertNotIn("local time", str(india))

    def test_ekadashi_date_of_the_city(self):
        def rows(place):
            q = "&".join(f"{k}={v}" for k, v in place.items())
            return self.c.get(f"/api/ekadashi/all?year=2027&{q}").get_json()

        india = self.c.get("/api/ekadashi/all?year=2027").get_json()
        self.assertEqual(rows(DELHI), india)
        ny = rows(NY)
        self.assertEqual(ny["timezone"], "America/New_York")
        self.assertEqual(ny["data"][0]["slug"], "saphala")
        self.assertEqual(ny["data"][0]["vrat_date"], "2027-01-02")
        self.assertEqual(india["data"][0]["vrat_date"], "2027-01-03")
        self.assertGreaterEqual(ny["count"], 23)

    def test_pradosh_on_the_local_evening(self):
        for place, offsets in ((NY, ("-05:00", "-04:00")), (SYDNEY, ("+11:00", "+10:00"))):
            got = self.post("/api/events/pradosh", {**place, "date": "2027-01-10", "year": 2027})
            self.assertGreaterEqual(len(got["calendar"]), 23)
            for row in got["calendar"]:
                if row["date"]:
                    self.assertEqual(row["sunset"][:10], row["date"])
                    self.assertIn(row["sunset"][11:13], ("16", "17", "18", "19", "20"))
                    self.assertTrue(row["sunset"].endswith(offsets), row["sunset"])
            self.assertIn(got["next"]["tithi_at_sunset"], (12, 13, 27, 28))

    def test_kharmas_same_instant_local_clock(self):
        ny = self.post("/api/events/kharmas", {**NY, "year": 2026, "at": "2026-12-26T00:00:00+05:30"})
        india = self.post("/api/events/kharmas", {**DELHI, "year": 2026, "at": "2026-12-26T00:00:00+05:30"})
        from datetime import datetime
        a, b = ny["current"]["end"]["ingress"], india["current"]["end"]["ingress"]
        self.assertTrue(a.endswith("-05:00"))
        self.assertEqual(datetime.fromisoformat(a), datetime.fromisoformat(b))


if __name__ == "__main__":
    unittest.main()
