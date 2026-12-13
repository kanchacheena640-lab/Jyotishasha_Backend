"""POST /api/lal-kitab/chart: drishti/soya rules, validation, rate limit, privacy, cache, size,
and a real-ephemeris golden check (skipped if pyswisseph is not installed).
Run: python -m pytest -q test_lal_kitab_chart.py
"""
import io
import json
import logging
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")
os.environ.pop("REDIS_URL", None)  # limiter falls back to in-memory

from flask import Flask  # noqa: E402

from modules.lal_kitab import chart_service, drishti  # noqa: E402
from modules.payments.lal_kitab_evidence import SIGNS, build_lal_kitab_evidence  # noqa: E402
from modules.reviews import rate_limit  # noqa: E402
from routes import routes_lal_kitab as route_mod  # noqa: E402
from services.birth_timezone_resolver import BirthTimezoneError  # noqa: E402

URL = "/api/lal-kitab/chart"
GOOD = {"dob": "1994-08-17", "tob": "06:45", "lat": 28.61, "lng": 77.21, "lang": "hi"}
CODE = chart_service.CODES

# Example chart used in the design note: Su1 Mo4 Ma10 Me1 Ju9 Ve2 Sa7 Ra12 Ke9
EXAMPLE = {"Sun": 1, "Moon": 4, "Mars": 10, "Mercury": 1, "Jupiter": 9,
           "Venus": 2, "Saturn": 7, "Rahu": 12, "Ketu": 9}


def fake_positions(houses, moon_house=None):
    """Planet dicts shaped like calculate_planet_positions(); house = sidereal sign number."""
    out = [{"name": "Ascendant (Lagna)", "sign": "Libra", "house": 1, "longitude": 190.0}]
    for name, h in houses.items():
        if name == "Moon" and moon_house:
            h = moon_house
        out.append({"name": name, "sign": SIGNS[h - 1], "longitude": (h - 1) * 30 + 10.0,
                    "retrograde": None if name in ("Rahu", "Ketu") else False})
    return out


def make_client():
    app = Flask(__name__)
    app.register_blueprint(route_mod.routes_lal_kitab)
    return app.test_client()


class Base(unittest.TestCase):
    def setUp(self):
        rate_limit.reset_memory_for_tests()
        chart_service.cache_clear()
        self.client = make_client()

    def post(self, body=None, **kw):
        return self.client.post(URL, json=GOOD if body is None else body, **kw)


class DrishtiRulesTest(unittest.TestCase):
    def test_table_exact_and_no_reverse_symmetry(self):
        self.assertEqual({h: list(t) for h, t in drishti.LK_DRISHTI.items()},
                         {1: [7], 2: [6], 3: [9, 11], 4: [10], 5: [9], 6: [12],
                          7: [1], 8: [2], 9: [3, 5], 10: [4], 11: [3], 12: [6]})
        self.assertIn(1, drishti.LK_DRISHTI[7])          # 7 -> 1 is a normal full aspect
        self.assertNotIn(2, drishti.LK_DRISHTI[6])       # 2 -> 6 does not make 6 -> 2

    def test_example_chart(self):
        f = drishti.analyse(EXAMPLE)
        self.assertEqual(f["sleeping_planets"], ["Jupiter", "Venus", "Rahu", "Ketu"])
        self.assertEqual(f["sleeping_houses"], [8, 11])
        self.assertEqual(f["looked_by"][6], [2, 12])

    def test_edges(self):
        # one planet alone: it looks at an empty house, so it sleeps
        self.assertEqual(drishti.analyse({"Sun": 1})["sleeping_planets"], ["Sun"])
        # two planets in 1 and 7 look at each other: both awake
        f = drishti.analyse({"Sun": 1, "Saturn": 7})
        self.assertEqual(f["sleeping_planets"], [])
        # an empty house that someone looks at is NOT sleeping; an occupied house never is
        self.assertNotIn(7, f["sleeping_houses"])
        self.assertNotIn(1, f["sleeping_houses"])
        # all planets in one house: a planet in 9 needs 3 AND 5 empty -> sleeps only if both empty
        # Sun in 9 looks at 3 and 5; Moon in 3 makes house 3 occupied, so Sun is awake, Moon (looks 9, Sun there) too
        self.assertEqual(drishti.analyse({"Sun": 9, "Moon": 3})["sleeping_planets"], [])
        self.assertEqual(drishti.analyse({"Sun": 9})["sleeping_planets"], ["Sun"])

    def test_rahu_ketu_count_as_planets(self):
        f = drishti.analyse({"Sun": 1, "Rahu": 7})
        self.assertEqual(f["sleeping_planets"], [])   # Rahu in 7 makes house 7 occupied for Sun

    def test_partial_aspects_flag(self):
        with mock.patch.dict(os.environ, {"LK_PARTIAL_ASPECTS": ""}):
            self.assertFalse(drishti.partial_aspects_enabled())
        with mock.patch.dict(os.environ, {"LK_PARTIAL_ASPECTS": "1"}):
            self.assertTrue(drishti.partial_aspects_enabled())
        self.assertEqual(drishti.partial_aspects({1, 4}), [[1, 4, 50], [1, 8, 25], [4, 7, 50]])
        self.assertEqual(drishti.partial_aspects({4}), [[4, 7, 50]])


class ResponseTest(Base):
    def call(self, houses=EXAMPLE, body=None, **kw):
        with mock.patch.object(chart_service, "_positions", return_value=fake_positions(houses)) as m:
            r = self.post(body, **kw)
        return r, m

    def test_matches_locked_evidence(self):
        r, _ = self.call()
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        ev = build_lal_kitab_evidence({"planets": fake_positions(EXAMPLE)})
        by_code = {p["n"]: p for p in d["p"]}
        for pl in ev["placements"]:
            row = by_code[CODE[pl["planet"]]]
            self.assertEqual((row["h"], bool(row["pk"]), row["d"]),
                             (pl["house"], pl["pakka"], {"uchch": "u", "neech": "n", None: None}[pl["dignity"]]))
        self.assertEqual(d["weak"], [CODE[p] for p in ev["weak"]])
        self.assertEqual([x["k"] for x in d["rin"]], [x["key"] for x in ev["rin"]])
        self.assertEqual(d["rin"][0]["t"], ev["rin"][0]["hi"])
        self.assertEqual(d["rin"][0]["u"], ev["rin"][0]["upay_hi"])
        self.assertEqual(d["sleep"]["g"], ["Ju", "Ve", "Ra", "Ke"])
        self.assertEqual(d["sleep"]["h"], [8, 11])
        self.assertEqual(d["v"], 1)
        self.assertIsNone(by_code["Ra"]["r"])
        self.assertEqual(by_code["Sa"]["r"], 0)

    def test_explanations_honour_lang(self):
        hi = self.call()[0].get_json()
        self.assertEqual(hi["sleep"]["tg"]["Ju"], "गुरु सोया हुआ है क्योंकि घर 3 और 5 खाली हैं।")
        self.assertEqual(hi["sleep"]["tg"]["Ve"], "शुक्र सोया हुआ है क्योंकि घर 6 खाली है।")
        self.assertIn("घर 8 सोया हुआ है", hi["sleep"]["th"]["8"])
        en = self.call(body=dict(GOOD, lang="en"))[0].get_json()
        self.assertEqual(en["sleep"]["tg"]["Ju"], "Jupiter is asleep because houses 3 and 5 are empty.")
        self.assertEqual(en["sleep"]["tg"]["Ve"], "Venus is asleep because house 6 is empty.")
        self.assertEqual(en["sleep"]["th"]["11"], "House 11 is asleep: it is empty and no planet looks at it.")
        self.assertEqual(set(en["up"]), {"Ra", "Ve", "Ju", "Ke"})   # weak or sleeping planets only
        self.assertTrue(en["rin"][0]["u"].isascii())

    def test_partial_flag_in_response_never_changes_soya(self):
        off = self.call()[0].get_json()
        self.assertNotIn("pa", off)
        with mock.patch.dict(os.environ, {"LK_PARTIAL_ASPECTS": "1"}):
            on = self.call()[0].get_json()
        self.assertIn("pa", on)
        self.assertEqual(on["sleep"], off["sleep"])
        self.assertEqual([p["sl"] for p in on["p"]], [p["sl"] for p in off["p"]])

    def test_tob_missing_uses_noon_and_flags(self):
        body = {k: v for k, v in GOOD.items() if k != "tob"}
        r, m = self.call(body=body)
        d = r.get_json()
        self.assertTrue(d["tob_assumed"])
        self.assertEqual(m.call_args_list[0].args[1], "12:00")
        self.assertFalse(d["moon_amb"])                    # same Moon house at all three times
        self.assertFalse(self.call(body=GOOD)[0].get_json()["tob_assumed"])

    def test_moon_ambiguous_when_house_changes_during_day(self):
        calls = []

        def pos(dob, tob, lat, lng):
            calls.append(tob)
            return fake_positions(EXAMPLE, moon_house=5 if tob == "23:59" else None)
        body = {k: v for k, v in GOOD.items() if k != "tob"}
        with mock.patch.object(chart_service, "_positions", side_effect=pos):
            d = self.post(body).get_json()
        self.assertEqual(calls, ["12:00", "00:00", "23:59"])
        self.assertTrue(d["moon_amb"])

    def test_cache_computes_once_and_serves_both_languages(self):
        _, m = self.call()
        self.call(body=dict(GOOD, lang="en"))
        self.call(body=dict(GOOD, lat=28.611, lng=77.209))   # same after 2-decimal rounding
        self.assertEqual(m.call_count, 1)

    def test_size_and_no_store(self):
        r, _ = self.call()
        self.assertLessEqual(len(r.data), 4096)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertIn("application/json", r.content_type)
        self.assertIn("सोया", r.get_data(as_text=True))      # raw UTF-8, not \u escapes


class ValidationTest(Base):
    def err(self, body=None, status=400, **kw):
        with mock.patch.object(chart_service, "_positions", return_value=fake_positions(EXAMPLE)):
            r = self.post(body, **kw)
        self.assertEqual(r.status_code, status, r.get_data(as_text=True))
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        return r.get_json()["err"] if r.is_json else None

    def test_bad_inputs(self):
        cases = [
            (dict(GOOD, dob="1899-12-31"), "bad_dob"), (dict(GOOD, dob="2999-01-01"), "bad_dob"),
            (dict(GOOD, dob="1994-02-30"), "bad_dob"), (dict(GOOD, dob="1994-8-17"), "bad_dob"),
            (dict(GOOD, dob=19940817), "bad_dob"), ({k: v for k, v in GOOD.items() if k != "dob"}, "bad_dob"),
            (dict(GOOD, tob="24:00"), "bad_tob"), (dict(GOOD, tob="6:45"), "bad_tob"), (dict(GOOD, tob=645), "bad_tob"),
            (dict(GOOD, lat=91), "bad_coords"), (dict(GOOD, lng=-181), "bad_coords"),
            (dict(GOOD, lat="28.6"), "bad_coords"), (dict(GOOD, lat=True), "bad_coords"),
            (dict(GOOD, lat=float("nan")), "bad_coords"), ({k: v for k, v in GOOD.items() if k != "lng"}, "bad_coords"),
            (dict(GOOD, lang="fr"), "bad_lang"),
            (dict(GOOD, name="Ram"), "bad_body"), ([1, 2], "bad_body"),
        ]
        for body, code in cases:
            with self.subTest(body=body):
                self.assertEqual(self.err(body), code)

    def test_body_and_content_type(self):
        r = self.client.post(URL, data="{not json", content_type="application/json")
        self.assertEqual((r.status_code, r.get_json()["err"]), (400, "bad_body"))
        r = self.client.post(URL, data=json.dumps(GOOD), content_type="text/plain")
        self.assertEqual((r.status_code, r.get_json()["err"]), (415, "bad_body"))
        big = json.dumps(dict(GOOD, pad="x" * 2000))
        r = self.client.post(URL, data=big, content_type="application/json")
        self.assertEqual((r.status_code, r.get_json()["err"]), (413, "bad_body"))
        self.assertEqual(r.headers["Cache-Control"], "no-store")

    def test_defaults_to_hi(self):
        body = {k: v for k, v in GOOD.items() if k != "lang"}
        with mock.patch.object(chart_service, "_positions", return_value=fake_positions(EXAMPLE)):
            d = self.post(body).get_json()
        self.assertIn("सोया", d["sleep"]["tg"]["Ju"])

    def test_timezone_failure_is_422(self):
        with mock.patch.object(chart_service, "_positions",
                               side_effect=BirthTimezoneError("tz_not_found", "secret detail 1994-08-17")):
            r = self.post()
        self.assertEqual((r.status_code, r.get_json()), (422, {"ok": False, "err": "tz_unresolved"}))

    def test_rate_limit(self):
        with mock.patch.object(route_mod, "IP_LIMIT", (3, 60)), \
                mock.patch.object(chart_service, "_positions", return_value=fake_positions(EXAMPLE)):
            codes = [self.post().status_code for _ in range(5)]
        self.assertEqual(codes, [200, 200, 200, 429, 429])
        with mock.patch.object(route_mod, "IP_LIMIT", (3, 60)):
            r = self.post(dict(GOOD, dob="bad"))      # limiter runs before validation
        self.assertEqual((r.status_code, r.get_json()["err"]), (429, "rate_limited"))


class PrivacyTest(Base):
    def test_no_birth_data_in_output_logs_or_error_body(self):
        secrets = ["1994-08-17", "06:45", "28.61", "77.21", "28.6", "77.2"]
        boom = ValueError("bad value for dob 1994-08-17 06:45 lat 28.61 lng 77.21")
        out, err = io.StringIO(), io.StringIO()
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(logging.DEBUG)
        try:
            with redirect_stdout(out), redirect_stderr(err), \
                    mock.patch.object(chart_service, "_positions", side_effect=boom):
                r = self.post()
            self.assertEqual((r.status_code, r.get_json()), (500, {"ok": False, "err": "server"}))
            with redirect_stdout(out), redirect_stderr(err), \
                    mock.patch.object(chart_service, "_positions", return_value=fake_positions(EXAMPLE)):
                self.assertEqual(self.post().status_code, 200)
        finally:
            logging.getLogger().removeHandler(handler)
        blob = out.getvalue() + err.getvalue() + stream.getvalue()
        self.assertIn("ValueError", stream.getvalue())    # something was logged...
        for s in secrets:
            self.assertNotIn(s, blob)                      # ...but never the birth data


@unittest.skipUnless(__import__("importlib").util.find_spec("swisseph"), "pyswisseph not installed")
class RealEphemerisGoldenTest(Base):
    """Real Swiss Ephemeris, no mocks (needs timezonefinder + pytz as in production)."""

    def test_independence_chart_1947(self):
        # 15-08-1947 00:00 IST, New Delhi: Sun, Moon and Saturn are all in sidereal Cancer.
        r = self.post({"dob": "1947-08-15", "tob": "00:00", "lat": 28.61, "lng": 77.21, "lang": "en"})
        self.assertEqual(r.status_code, 200)
        by = {p["n"]: p for p in r.get_json()["p"]}
        self.assertEqual((by["Su"]["h"], by["Mo"]["h"], by["Sa"]["h"]), (4, 4, 4))

    def test_structure_invariants_and_size(self):
        r = self.post()
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        by = {p["n"]: p for p in d["p"]}
        self.assertEqual((by["Ra"]["h"] - by["Ke"]["h"]) % 12, 6)      # nodes are opposite
        self.assertEqual(by["Su"]["h"], 5)                              # sidereal Sun, 17 Aug = Leo
        self.assertEqual(sum(len(h["p"]) for h in d["h"]), 9)
        self.assertLessEqual(len(r.data), 4096)

    def test_unknown_time_real(self):
        d = self.post({"dob": "1994-08-17", "lat": 28.61, "lng": 77.21}).get_json()
        self.assertTrue(d["tob_assumed"])
        self.assertIn(d["moon_amb"], (True, False))

    def test_foreign_birthplace_uses_local_time(self):
        a = self.post({"dob": "1990-06-01", "tob": "10:00", "lat": 40.71, "lng": -74.0}).get_json()
        b = self.post({"dob": "1990-06-01", "tob": "10:00", "lat": 28.61, "lng": 77.21}).get_json()
        self.assertTrue(a["ok"] and b["ok"])


if __name__ == "__main__":
    unittest.main()
