"""Muhurat scoring reads Krishna paksha tithis by their number inside the paksha (services/muhurth_engine.py).

Krishna Ashtami (23) / Navami (24) must be avoided like Shukla 8 / 9; Krishna Dvitiya (17) allowed like 2;
Purnima (15) and Amavasya (30) keep their own numbers. No network.
"""
import unittest

from services.muhurth_engine import _score_and_reasons

RULES = {"allowed_tithis": [2, 3, 5, 7, 10, 11, 13], "avoid_tithis": [4, 8, 9, 14, 15, 30]}


def day(num, name):
    return {"tithi": {"number": num, "name": name}, "weekday": "Sunday",
            "nakshatra": {"name": "X"}, "yoga": {"name": "Y"}, "karan": {"name": "Z"}}


class KrishnaTithiTests(unittest.TestCase):
    def reason(self, num, name):
        _, reasons = _score_and_reasons(day(num, name), RULES)
        return reasons[0]

    def test_krishna_rikta_and_ashtami_avoided(self):
        self.assertEqual(self.reason(23, "Ashtami"), "Tithi Ashtami avoided")
        self.assertEqual(self.reason(24, "Navami"), "Tithi Navami avoided")
        self.assertEqual(self.reason(29, "Chaturdashi"), "Tithi Chaturdashi avoided")

    def test_krishna_good_tithis_allowed(self):
        self.assertEqual(self.reason(17, "Dvitiya"), "Tithi Dvitiya allowed")
        self.assertEqual(self.reason(26, "Ekadashi"), "Tithi Ekadashi allowed")

    def test_purnima_and_amavasya_unchanged(self):
        self.assertEqual(self.reason(15, "Purnima"), "Tithi Purnima avoided")
        self.assertEqual(self.reason(30, "Amavasya"), "Tithi Amavasya avoided")

    def test_shukla_unchanged(self):
        self.assertEqual(self.reason(8, "Ashtami"), "Tithi Ashtami avoided")
        self.assertEqual(self.reason(2, "Dvitiya"), "Tithi Dvitiya allowed")

    def test_score_difference(self):
        good, _ = _score_and_reasons(day(17, "Dvitiya"), RULES)
        bad, _ = _score_and_reasons(day(23, "Ashtami"), RULES)
        self.assertEqual(good - bad, 5)


if __name__ == "__main__":
    unittest.main()
