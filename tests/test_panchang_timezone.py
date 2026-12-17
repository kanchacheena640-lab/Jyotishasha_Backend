"""Panchang for cities outside India (tz param, Dec 2026)."""
import unittest
from datetime import date

from services.panchang_engine import calculate_panchang


def minutes(hhmm):
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


class PanchangTimezoneTest(unittest.TestCase):
    def test_new_york_local_clock(self):
        r = calculate_panchang(date(2026, 12, 18), 40.7128, -74.006, "en", tz="America/New_York")
        self.assertEqual(r["timezone"], "America/New_York")
        self.assertLessEqual(abs(minutes(r["sunrise"]) - minutes("07:16")), 3)   # NOAA ~07:16 EST
        self.assertLessEqual(abs(minutes(r["sunset"]) - minutes("16:31")), 3)
        # Friday Rahu Kaal = 4th eighth of the day, inside the local morning.
        self.assertTrue(minutes(r["sunrise"]) < minutes(r["rahu_kaal"]["start"]) < minutes(r["sunset"]))
        self.assertEqual(r["chaughadiya"]["day"][0]["start"], r["sunrise"])
        self.assertTrue(r["tithi"]["start_ist"] < r["tithi"]["end_ist"])

    def test_toronto_summer_dst(self):
        r = calculate_panchang(date(2027, 7, 1), 43.6532, -79.3832, "en", tz="America/Toronto")
        self.assertLessEqual(abs(minutes(r["sunrise"]) - minutes("05:37")), 4)   # EDT
        self.assertLessEqual(abs(minutes(r["sunset"]) - minutes("21:03")), 4)
        self.assertEqual(r["weekday"], "Thursday")

    def test_default_is_ist(self):
        r = calculate_panchang(date(2026, 12, 18), 28.6139, 77.209, "en")
        self.assertEqual(r["timezone"], "Asia/Kolkata")
        self.assertLessEqual(abs(minutes(r["sunrise"]) - minutes("07:08")), 3)


if __name__ == "__main__":
    unittest.main()
