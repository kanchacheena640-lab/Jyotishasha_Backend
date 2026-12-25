import json
import unittest

from flask import Flask

from modules.western.chart import WesternInputError, birth_chart, match, season
from routes.routes_western import routes_western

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

    def test_routes(self):
        app = Flask(__name__)
        app.register_blueprint(routes_western)
        c = app.test_client()
        r = c.post("/api/western/chart", json={"dob": "1961-08-04", "tob": "19:24", "latitude": 21.3, "longitude": -157.86})
        self.assertEqual(r.get_json()["chart"]["planets"]["Moon"]["sign"], "Gemini")
        self.assertEqual(c.post("/api/western/season", json={"dob": "1990-01-01"}).status_code, 200)
        self.assertEqual(c.post("/api/western/match", json={"first": {"dob": "1990-01-01"}, "second": {"dob": "1991-01-01"}}).status_code, 200)
        for bad in ([], {}, {"dob": "x"}, {"dob": "1990-01-01", "latitude": "a", "longitude": 2}):
            self.assertEqual(c.post("/api/western/chart", data=json.dumps(bad), content_type="application/json").status_code, 400)


if __name__ == "__main__":
    unittest.main()
