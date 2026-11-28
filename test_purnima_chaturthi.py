"""Purnima and Shukla (Vinayaka / Ganesh) Chaturthi observance days.

Reference: Drik Panchang, New Delhi (28°38'N 77°13'E), fetched 2026-11-28:
  vrats/purnimasidates.html?year=YYYY          ("<Month> Purnima" full-moon day, NOT the "Vrat" day)
  Lucknow cases: the same pages with &geoname-id=1264733, fetched 2026-11-29.
  vrats/vinayaka-chaturthi-dates.html?year=YYYY
  festivals/ganesh-chaturthi/ganesh-chaturthi-date-time.html?year=YYYY
Rules under test (services/events_engine.py):
  Purnima   - first day whose sunrise falls in Purnima; Kshaya -> the day it occurs in.
  Chaturthi - day whose Madhyahna overlaps Shukla Chaturthi most; none -> the day it begins.
"""
import unittest
from datetime import date, timedelta

from flask import Flask

import services.events_engine as ev
from routes.routes_events import routes_events
from services.panchang_engine import calculate_panchang

DELHI = (28.61, 77.23)
LUCKNOW = (26.8467, 80.9462)

DRIK_PURNIMA = """
2025-01-13 2025-02-12 2025-03-14 2025-04-12 2025-05-12 2025-06-11 2025-07-10 2025-08-09 2025-09-07 2025-10-07 2025-11-05 2025-12-04
2026-01-03 2026-02-01 2026-03-03 2026-04-02 2026-05-01 2026-05-31 2026-06-29 2026-07-29 2026-08-28 2026-09-26 2026-10-26 2026-11-24 2026-12-23
2027-01-22 2027-02-20 2027-03-22 2027-04-20 2027-05-20 2027-06-18 2027-07-18 2027-08-17 2027-09-15 2027-10-15 2027-11-14 2027-12-13
2028-01-12 2028-02-10 2028-03-10 2028-04-09 2028-05-08 2028-06-07 2028-07-06 2028-08-05 2028-09-03 2028-10-03 2028-11-02 2028-12-01 2028-12-31
2029-01-30 2029-02-28 2029-03-30 2029-04-28 2029-05-27 2029-06-26 2029-07-25 2029-08-24 2029-09-22 2029-10-22 2029-11-21 2029-12-20
2030-01-19 2030-02-18 2030-03-19 2030-04-18 2030-05-17 2030-06-15 2030-07-15 2030-08-13 2030-09-11 2030-10-11 2030-11-10 2030-12-09
""".split()
# Purnima ends within a minute of sunrise (06:35/06:36, 11 Mar 2028): decided by
# the sunrise model, not by the observance rule. Known, documented limitation.
PURNIMA_SUNRISE_EDGE = {"2028-03-10": "2028-03-11"}

DRIK_VINAYAKA = """
2025-01-03 2025-02-01 2025-03-03 2025-04-01 2025-05-01 2025-05-30 2025-06-28 2025-07-28 2025-08-27 2025-09-25 2025-10-25 2025-11-24 2025-12-24
2026-01-22 2026-02-21 2026-03-22 2026-04-20 2026-05-20 2026-06-18 2026-07-17 2026-08-16 2026-09-14 2026-10-14 2026-11-13 2026-12-13
2027-01-11 2027-02-10 2027-03-12 2027-04-10 2027-05-09 2027-06-08 2027-07-07 2027-08-05 2027-09-04 2027-10-03 2027-11-02 2027-12-02 2027-12-31
2028-01-30 2028-02-29 2028-03-30 2028-04-28 2028-05-27 2028-06-26 2028-07-25 2028-08-23 2028-09-21 2028-10-21 2028-11-20 2028-12-19
2029-01-18 2029-02-17 2029-03-19 2029-04-17 2029-05-17 2029-06-15 2029-07-15 2029-08-13 2029-09-11 2029-10-10 2029-11-09 2029-12-08
2030-01-07 2030-02-06 2030-03-08 2030-04-06 2030-05-06 2030-06-05 2030-07-04 2030-08-03 2030-09-01 2030-09-30 2030-10-30 2030-11-28 2030-12-27
""".split()
DRIK_GANESH = ["2025-08-27", "2026-09-14", "2027-09-04", "2028-08-23", "2029-09-11", "2030-09-01"]

_PANCHANG = {}


def panchang(day, lat=DELHI[0], lon=DELHI[1]):
    key = (day, lat, lon)
    if key not in _PANCHANG:
        _PANCHANG[key] = calculate_panchang(day, lat, lon, "en")
    return _PANCHANG[key]


def hits(detector, ref, lat=DELHI[0], lon=DELHI[1]):
    """Days in ref-2 .. ref+2 that the per-day detector marks."""
    d0 = date.fromisoformat(ref)
    out = []
    for k in range(-2, 3):
        day = d0 + timedelta(days=k)
        if detector(panchang(day, lat, lon), lat, lon):
            out.append(str(day))
    return out


class PurnimaTests(unittest.TestCase):
    def test_matches_drik_2025_2030(self):
        for ref in DRIK_PURNIMA:
            with self.subTest(ref=ref):
                self.assertEqual(hits(ev.get_purnima_details, ref), [PURNIMA_SUNRISE_EDGE.get(ref, ref)])

    def test_kshaya_purnima_december_2026_is_not_skipped(self):
        # Purnima 23 Dec 10:47 -> 24 Dec 06:58 touches no sunrise.
        nxt = ev.find_next_purnima(date(2026, 11, 28), *DELHI, "en")
        self.assertEqual(nxt["date"], "2026-12-23")
        self.assertEqual(nxt["paksha"], "Shukla")
        self.assertEqual(nxt["tithi_start"].strftime("%Y-%m-%d %H:%M"), "2026-12-23 10:47")
        self.assertEqual(ev.find_next_purnima(date(2026, 12, 23), *DELHI, "en")["date"], "2027-01-22")

    def test_reports_purnima_day_not_purnima_vrat_day(self):
        # Drik lists the Vrat (fast) a day earlier in these months; the detector
        # reports the Purnima (full-moon) day only.
        for vrat_day, purnima_day in (("2026-04-01", "2026-04-02"), ("2026-08-27", "2026-08-28"),
                                      ("2027-11-13", "2027-11-14")):
            with self.subTest(purnima_day=purnima_day):
                self.assertEqual(hits(ev.get_purnima_details, purnima_day), [purnima_day])
                self.assertNotIn(vrat_day, hits(ev.get_purnima_details, purnima_day))

    def test_lucknow_purnima_days_where_they_differ_from_delhi(self):
        # Drik Panchang, Lucknow (geoname-id=1264733): the notification scheduler's location.
        for ref in ("2026-12-24", "2028-03-11", "2028-12-02", "2025-04-12", "2027-02-20"):
            with self.subTest(ref=ref):
                self.assertEqual(hits(ev.get_purnima_details, ref, *LUCKNOW), [ref])
        self.assertEqual(hits(ev.get_vinayaka_chaturthi_details, "2027-01-11", *LUCKNOW), ["2027-01-11"])

    def test_vriddhi_purnima_is_reported_once(self):
        # Jyeshtha 2027: Purnima 18 Jun 04:34 -> 19 Jun 06:13 spans both sunrises.
        self.assertEqual(hits(ev.get_purnima_details, "2027-06-18"), ["2027-06-18"])
        self.assertNotEqual(ev.find_next_purnima(date(2027, 6, 18), *DELHI, "en")["date"], "2027-06-19")


class ShuklaChaturthiTests(unittest.TestCase):
    def test_vinayaka_matches_drik_2025_2030(self):
        for ref in DRIK_VINAYAKA:
            with self.subTest(ref=ref):
                self.assertEqual(hits(ev.get_vinayaka_chaturthi_details, ref), [ref])

    def test_ganesh_chaturthi_2025_2030(self):
        for ref in DRIK_GANESH:
            with self.subTest(ref=ref):
                row = ev.get_vinayaka_chaturthi_details(panchang(date.fromisoformat(ref)), *DELHI)
                self.assertEqual((row["name_en"], row["slug"]), ("Ganesh Chaturthi", "ganesh-chaturthi"))
        # 2026: sunrise-only gave 15 Sep; 2029: Kshaya Chaturthi was missed entirely.
        self.assertEqual(ev.find_next_vinayaka_chaturthi(date(2026, 9, 1), *DELHI)["date"], "2026-09-14")
        nxt = ev.find_next_vinayaka_chaturthi(date(2029, 9, 1), *DELHI)
        self.assertEqual((nxt["date"], nxt["slug"], nxt["paksha"]), ("2029-09-11", "ganesh-chaturthi", "Shukla"))
        self.assertEqual(nxt["tithi_start"].strftime("%Y-%m-%d %H:%M"), "2029-09-11 06:09")

    def test_without_coordinates_matches_exact_coordinates(self):
        # Backward-compatible one-argument call (neighbour days approximated).
        for ref in DRIK_GANESH + ["2028-09-21", "2029-10-10", "2025-12-24", "2027-12-02"]:
            with self.subTest(ref=ref):
                d0 = date.fromisoformat(ref)
                for k in range(-1, 2):
                    p = panchang(d0 + timedelta(days=k))
                    self.assertEqual(bool(ev.get_vinayaka_chaturthi_details(p)),
                                     bool(ev.get_vinayaka_chaturthi_details(p, *DELHI)))
                    self.assertEqual(bool(ev.get_purnima_details(p)), bool(ev.get_purnima_details(p, *DELHI)))


class ApiContractTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(routes_events, url_prefix="/api/events")
        self.client = app.test_client()

    def test_purnima_and_vinayaka_responses_keep_their_shape(self):
        keys = {"type", "date", "name_en", "name_hi", "slug", "tithi_start", "tithi_end", "paksha"}
        body = self.client.post("/api/events/purnima", json={"date": "2026-12-23"}).get_json()
        self.assertEqual(set(body), {"today", "next"})
        self.assertEqual(set(body["today"]), keys)
        self.assertEqual(body["today"]["date"], "2026-12-23")
        body = self.client.post("/api/events/vinayaka", json={"date": "2029-09-11"}).get_json()
        self.assertEqual(set(body["today"]), keys | {"month"})
        self.assertEqual(body["today"]["name_en"], "Ganesh Chaturthi")
        self.assertIsNone(self.client.post("/api/events/vinayaka", json={"date": "2026-09-15"}).get_json()["today"])


if __name__ == "__main__":
    unittest.main()
