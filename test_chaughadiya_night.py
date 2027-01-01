"""Night chaughadiya of each weekday, as printed in every Panchang (checked against Drik Panchang, 02-01-2027)."""
import unittest
from datetime import date, datetime, timedelta

from services.panchang_engine import CHAUGHADIYA_NIGHT, _calculate_chaughadiya

FIRST = {"Sunday": "Shubh", "Monday": "Chal", "Tuesday": "Kaal", "Wednesday": "Udveg", "Thursday": "Amrit", "Friday": "Rog",
         "Saturday": "Labh"}
ORDER = ["Shubh", "Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg"]


class NightChaughadiya(unittest.TestCase):
    def test_every_night_follows_the_one_order_from_its_own_start(self):
        for weekday, first in FIRST.items():
            i = ORDER.index(first)
            self.assertEqual(CHAUGHADIYA_NIGHT[weekday], [ORDER[(i + n) % 7] for n in range(8)], weekday)

    def test_the_night_of_a_thursday(self):
        day = date(2027, 1, 7)
        rise = datetime(2027, 1, 7, 6, 56)
        night = _calculate_chaughadiya(day, rise, rise + timedelta(hours=10, minutes=34))["night"]
        self.assertEqual([x["name_en"] for x in night], ["Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit"])
        self.assertEqual((night[0]["start"], night[-1]["end"]), ("17:30", "06:56"))


if __name__ == "__main__":
    unittest.main()
