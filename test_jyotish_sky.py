"""jyotish_sky: positions, vakri, ayanamsa, Lagna, moonrise, and the same answer on every thread.

RECORDED holds what the site showed for these moments before 30-12-2026, when it still used
another ephemeris. The new positions must stay within 30 arc seconds of them (Lagna and
ayanamsa closer), so a wrong formula or a wrong time scale cannot slip in.
"""
import threading
import unittest
from datetime import date, datetime

import pytz

import jyotish_sky as sky
import transit_engine
from services.astro_core import sidereal_longitudes
from services.moon_calc import get_moon_rise_set

GRAHAS = (sky.SUN, sky.MOON, sky.MERCURY, sky.VENUS, sky.MARS, sky.JUPITER, sky.SATURN, sky.RAHU)

# UT moment: (sidereal longitudes in GRAHAS order, D direct / R vakri, ayanamsa, Lagna at New Delhi)
RECORDED = {
    (1947, 8, 14, 18.5): ([117.989, 93.9835, 103.6743, 112.5612, 67.4562, 205.8777, 110.473, 35.0697], 'DDDDDDDR', 23.12545, 37.7276),
    (1965, 3, 2, 3.0): ([317.9577, 303.2237, 323.2688, 307.6262, 148.2153, 26.8025, 314.6794, 55.4249], 'DDDDRDDR', 23.37053, 353.49),
    (1990, 1, 16, 4.5): ([272.0568, 152.2988, 257.1652, 276.5527, 236.6772, 69.5643, 263.674, 293.9359], 'DDRRDRDR', 23.71799, 322.1807),
    (2008, 11, 26, 15.25): ([220.7572, 209.0116, 221.282, 262.6808, 223.4122, 267.3218, 146.6733, 288.8502], 'DDDDDDDR', 23.98147, 88.5455),
    (2026, 9, 7, 12.0): ([140.6588, 92.8936, 150.2889, 183.8352, 83.2531, 110.8177, 349.0577, 304.7274], 'DDDDDDRR', 24.22985, 299.6969),
    (2050, 6, 1, 0.0): ([46.1685, 173.055, 26.2699, 82.5158, 291.5028, 96.9671, 284.2137, 205.4195], 'DDDDDDRR', 24.56139, 46.6911),
}


def gap_arcsec(a, b):
    return abs((a - b + 180) % 360 - 180) * 3600


class Positions(unittest.TestCase):
    def test_recorded_moments(self):
        for moment, (longitudes, motion, ayanamsa, lagna) in RECORDED.items():
            jd = sky.julian_day(*moment)
            for graha, expected, way in zip(GRAHAS, longitudes, motion):
                with self.subTest(moment=moment, graha=graha):
                    self.assertLess(gap_arcsec(sky.sidereal_longitude(jd, graha), expected), 30)
                    self.assertEqual(sky.is_retrograde(jd, graha), way == "R")
            self.assertLess(gap_arcsec(sky.ayanamsa(jd), ayanamsa), 0.1)
            self.assertLess(gap_arcsec(sky.tropical_ascendant(jd, 28.61, 77.21) - sky.ayanamsa(jd), lagna), 15)

    def test_lahiri_definition(self):
        """23 deg 15' 00.658" from the true equinox on 21 March 1956."""
        jd = sky.julian_day(1956, 3, 21)
        true_value = sky.tropical_longitude(jd, sky.SUN) - sky.sidereal_longitude(jd, sky.SUN)
        self.assertLess(gap_arcsec(true_value, 23 + 15 / 60 + 0.658 / 3600), 0.001)

    def test_leap_seconds(self):
        """The Sun moves smoothly through a leap second and through 1972, where the time scale changes source."""
        for day in ((1972, 1, 1), (1999, 1, 1), (2017, 1, 1)):
            jd = sky.julian_day(*day)
            step = gap_arcsec(sky.tropical_longitude(jd + 0.001, sky.SUN), sky.tropical_longitude(jd - 0.001, sky.SUN))
            self.assertAlmostEqual(step, 7.33, delta=0.2)

    def test_julian_day(self):
        self.assertEqual(sky.julian_day(2000, 1, 1, 12.0), 2451545.0)
        self.assertEqual(sky.julian_day(1900, 1, 1), 2415020.5)

    def test_moonrise(self):
        found = get_moon_rise_set(date(2026, 12, 24), 28.61, 77.23)
        self.assertRegex(found["moonrise"], r"^\d\d:\d\d [AP]M$")
        self.assertRegex(found["moonset"], r"^\d\d:\d\d [AP]M$")

    def test_moon_does_not_set_near_the_pole(self):
        answers = [sky.next_moonrise_and_moonset(sky.julian_day(2026, 12, d), 80.0, 20.0) for d in range(1, 28)]
        self.assertIn((None, None), answers)


class Threads(unittest.TestCase):
    def test_fresh_thread_gives_the_same_answer(self):
        """Mercury was 0.29 deg into Virgo at this moment; a thread without Lahiri once read Leo."""
        moment = datetime(2026, 9, 7, 12, tzinfo=pytz.UTC)
        jd = sky.julian_day(2026, 9, 7, 12)
        ist = moment.astimezone(pytz.timezone("Asia/Kolkata")).replace(tzinfo=None)

        def answer():
            return transit_engine.positions_at(jd), sidereal_longitudes(ist)

        seen = []
        thread = threading.Thread(target=lambda: seen.append(answer()))
        thread.start()
        thread.join()
        self.assertEqual(seen, [answer()])
        self.assertEqual(seen[0][0]["Mercury"]["rashi"], "Virgo")


if __name__ == "__main__":
    unittest.main()
