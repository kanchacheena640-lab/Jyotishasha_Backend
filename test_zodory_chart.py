import unittest

from flask import Flask

from modules.zodory.chart import WesternInputError, birth_chart, match, season
from datetime import date, timedelta

from modules.zodory import reading, texts
from modules.zodory.chart import SIGNS
from routes.routes_zodory import routes_zodory

# Published charts (Astrodatabank): Sun, Moon and Rising to the degree.
OBAMA = {"dob": "1961-08-04", "tob": "19:24", "lat": 21.3069, "lon": -157.8583}
DIANA = {"dob": "1961-07-01", "tob": "19:45", "lat": 52.8333, "lon": 0.5}


class Western(unittest.TestCase):
    def test_published_charts(self):
        for who, want in ((OBAMA, ("Leo 12.5", "Gemini 3.3", "Aquarius 18.0")),
                          (DIANA, ("Cancer 9.7", "Aquarius 25.0", "Sagittarius 18.4"))):
            c = birth_chart(**who)
            got = (c["planets"]["Sun"], c["planets"]["Moon"], c["houses"]["rising"])
            for g, w in zip(got, want):
                sign, degree = w.split()
                self.assertEqual(g["sign"], sign)
                self.assertAlmostEqual(g["degree"], float(degree), delta=0.3)

    def test_every_planet_has_a_house_and_cusps_go_round(self):
        c = birth_chart(**OBAMA)
        self.assertTrue(all(1 <= p["house"] <= 12 for p in c["planets"].values()))
        self.assertEqual(c["planets"]["Sun"]["house"], 6)
        self.assertEqual(birth_chart("1990-06-01", "10:00", 69.65, 18.96)["houses"]["system"], "Whole Sign")

    def test_date_only_never_guesses(self):
        c = birth_chart("1961-08-04")
        self.assertIsNone(c["houses"])
        self.assertEqual(c["planets"]["Sun"]["sign"], "Leo")
        self.assertFalse(any("Moon" in (a["a"], a["b"]) for a in c["aspects"]))
        self.assertEqual(birth_chart("1990-03-20")["uncertain_signs"]["Sun"], ["Pisces", "Aries"])
        # A time without a place cannot be put on a clock.
        self.assertFalse(birth_chart("1961-08-04", "19:24")["time_known"])

    def test_season(self):
        s = season("1961-07-01", "1991-01-15", "19:45", 52.8333, 0.5)
        self.assertEqual((s["age"], s["year"]["house"], s["year"]["sign"]), (29, 6, "Taurus"))
        self.assertTrue(s["solar_return"].startswith("1990-07-01") or s["solar_return"].startswith("1990-07-02"))
        self.assertIn(s["saturn_returns"][0]["dates"][0][:4], ("1990", "1991"))
        self.assertEqual(season("2000-02-29", "2026-02-28")["age"], 25)
        self.assertTrue(all(t["orb"] <= 2 for t in s["transits"]))

    def test_match_is_the_same_both_ways(self):
        one, two = match(OBAMA, DIANA), match(DIANA, OBAMA)
        self.assertEqual(one["score"], two["score"])
        self.assertEqual({k: v["score"] for k, v in one["sides"].items()}, {k: v["score"] for k, v in two["sides"].items()})
        self.assertEqual(match({"dob": "1990-01-01"}, {"dob": "1992-05-05"})["time_known"], [False, False])

    def test_scores_spread_out(self):
        scores = [match({"dob": f"{1980 + i % 25}-0{i % 9 + 1}-{i % 27 + 1:02d}"},
                        {"dob": f"{1982 + i * 7 % 23}-1{i % 3}-{i * 5 % 27 + 1:02d}"})["score"] for i in range(200)]
        self.assertGreater(max(scores) - min(scores), 25)
        self.assertTrue(50 <= sum(scores) / 200 <= 75, sum(scores) / 200)

    def test_bad_input(self):
        for bad in ({"dob": "31-12-1990"}, {"dob": "1800-01-01"}, {"dob": "1990-01-01", "tob": "25:00", "lat": 1.0, "lon": 32.0},
                    {"dob": "1990-01-01", "lat": 1.0}):
            with self.assertRaises(WesternInputError):
                birth_chart(**bad)

    def test_attraction_is_left_out_with_a_minor(self):
        on = date(2027, 1, 1)
        self.assertNotIn("spark", match({"dob": "1990-01-01"}, {"dob": "2009-01-02"}, on)["sides"])
        self.assertIn("spark", match({"dob": "1990-01-01"}, {"dob": "2009-01-01"}, on)["sides"])

    def test_every_text_is_there(self):
        for table in (texts.SUN, texts.MOON, texts.RISING):
            self.assertEqual(set(table), set(SIGNS))
        for table in (texts.YEAR, texts.MOON_HOUSE, texts.HOUSE):
            self.assertEqual(set(table), set(range(1, 13)))
        self.assertEqual(len(texts.ELEMENT_PAIR), 10)
        self.assertTrue(all(k == tuple(sorted(k)) for k in texts.ELEMENT_PAIR))
        self.assertNotIn("—", str([v for v in vars(texts).values() if isinstance(v, dict)]))

    def test_today_changes_and_always_has_a_reason(self):
        for person in (OBAMA, {"dob": "1996-08-04"}, {"dob": "1990-03-20"}):
            chart = birth_chart(**person)
            days = [reading.today(chart, date(2027, 1, 1) + timedelta(days=i), -300) for i in range(60)]
            self.assertTrue(all(d["title"] and d["why"] for d in days))
            seen = [(d["title"], (d["focus"] or {}).get("title")) for d in days]
            self.assertLessEqual(sum(a == b for a, b in zip(seen, seen[1:])), 9)  # a new line on most days
        full = [d["date"] for d in days if d["moon"]["lit"] >= 99]
        self.assertIn("2027-01-22", full)  # full moon 22 January 2027, 12:17 UTC
        self.assertEqual(next(d for d in days if d["date"] == "2027-01-22")["moon"]["phase"], "Full Moon")
        self.assertEqual([reading.moon_phase(a) for a in (0, 45, 90, 135, 180, 240, 270, 300, 357)],
                         ["New Moon", "Waxing Crescent", "First Quarter", "Waxing Gibbous", "Full Moon",
                          "Waning Gibbous", "Last Quarter", "Waning Crescent", "New Moon"])

    def test_date_only_big_three_and_year(self):
        chart = birth_chart("1990-03-20")
        three = reading.big_three(chart)
        self.assertEqual(three[0]["signs"], ["Pisces", "Aries"])
        self.assertEqual(three[2]["signs"], [])
        y = reading.year(season("1996-08-04", "2027-01-27"))
        self.assertEqual((y["house"], y["sign"], y["until"]), (7, None, "2027-08-04"))

    def test_routes(self):
        app = Flask(__name__)
        app.register_blueprint(routes_zodory)
        c = app.test_client()
        r = c.post("/api/zodory/me", json={"dob": "1961-08-04", "tob": "19:24", "latitude": 21.3, "longitude": -157.86,
                                           "date": "2027-01-27", "utc_offset": -300}).get_json()
        self.assertEqual(r["chart"]["planets"]["Moon"]["sign"], "Gemini")
        self.assertEqual([x["signs"][0] for x in r["big_three"]], ["Leo", "Gemini", "Aquarius"])
        m = c.post("/api/zodory/match", json={"first": {"dob": "1990-01-01"}, "second": {"dob": "1991-01-01"}}).get_json()["match"]
        self.assertEqual(len(m["sides"]), 4)
        self.assertIn("for fun", m["note"])
        for bad in ([], {}, {"dob": "x"}, {"dob": "2999-01-01"}, {"dob": "1990-01-01", "tob": 5},
                    {"dob": "1990-01-01", "utc_offset": "x"}, {"dob": "1990-01-01", "latitude": "a", "longitude": 2}):
            self.assertEqual(c.post("/api/zodory/me", json=bad).status_code, 400, bad)
        self.assertEqual(c.post("/api/zodory/match", json={"first": {"dob": "1990-01-01"}}).status_code, 400)

    def test_too_many_calls_are_refused(self):
        app = Flask(__name__)
        app.register_blueprint(routes_zodory)
        c = app.test_client()
        codes = [c.post("/api/zodory/me", json={}, headers={"X-Forwarded-For": "9.9.9.9"}).status_code for _ in range(60)]
        self.assertIn(429, codes)


if __name__ == "__main__":
    unittest.main()
