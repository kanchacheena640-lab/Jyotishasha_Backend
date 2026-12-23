"""Owner-only Consult Desk: vargas, facts, prompt, AI answer checks, routes (no network, no DB)."""
import json
import os
import time
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")
os.environ.setdefault("FCM_SERVICE_ACCOUNT_JSON", '{"project_id": "local-test"}')
os.environ.setdefault("ADMIN_BRIDGE_SECRET", "test-bridge-secret-123456789012345")
os.environ.pop("REDIS_URL", None)

import httpx
from flask import Flask
from flask_jwt_extended import JWTManager
from openai import NotFoundError

from extensions import db
from modules.consult_desk import service
from modules.consult_desk.facts import build_facts, known_periods, pratyantars
from modules.consult_desk.marks import ConsultDeskMark
from modules.consult_desk.prompt import build_prompt, parse_answer
from modules.consult_desk.summary import AREAS, build_summary, evaluate, planet_condition, summary_for_prompt
from modules.consult_desk.topics import detect_topic
from modules.consult_desk.vargas import SIGN_UAS, VARGA_LABELS, varga_sign
import modules.models_user  # noqa: F401  other models point to AppUser by name
from routes.routes_consult_desk import routes_consult_desk

KEY = {"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]}
BIRTH = {"dob": "1990-08-15", "tob": "10:30", "lat": 28.6139, "lng": 77.209}
TODAY = date(2026, 12, 24)
FACTS = build_facts(BIRTH, "career", TODAY)


def answer(**over):
    past = next(a["id"] for a in FACTS["dasha"]["antardashas"] if a["state"] == "past")
    future = next(a["id"] for a in FACTS["dasha"]["antardashas"] if a["state"] == "future")
    return {
        "direct_answer": "Haan.", "say_to_client": "Aapka samay theek hai.",
        "reasons": [{"factor": "10th lord", "meaning": "strong", "supports": True}],
        "timing": [{"period_id": future, "what": "badlav"}], "remedies": ["Surya ko jal"],
        "past_checks": [{"period_id": past, "ask": "Kya tab job badli thi?"}],
        "follow_ups": [{"question": "Kab?", "answer": "Agle saal"}],
        "confidence": {"level": "High", "why": "D1 aur D10 sahmat"}, **over,
    }


class VargaTests(unittest.TestCase):
    def test_textbook_values(self):
        # (longitude, varga, sign): odd sign Aries 0-30, even sign Taurus 30-60.
        for lon, varga, sign in [
            (1, "D2", "Leo"), (16, "D2", "Cancer"), (31, "D2", "Cancer"), (46, "D2", "Leo"),
            (1, "D4", "Aries"), (8, "D4", "Cancer"), (16, "D4", "Libra"), (23, "D4", "Capricorn"),
            (1, "D7", "Aries"), (31, "D7", "Scorpio"), (59, "D7", "Taurus"),
            (1, "D9", "Aries"), (31, "D9", "Capricorn"), (61, "D9", "Libra"), (91, "D9", "Cancer"),
            (1, "D10", "Aries"), (4, "D10", "Taurus"), (31, "D10", "Capricorn"),
            (1, "D12", "Aries"), (29, "D12", "Pisces"), (31, "D12", "Taurus"),
            (1, "D24", "Leo"), (31, "D24", "Cancer"),
            (4, "D30", "Aries"), (6, "D30", "Aquarius"), (11, "D30", "Sagittarius"), (19, "D30", "Gemini"), (26, "D30", "Libra"),
            (34, "D30", "Taurus"), (36, "D30", "Virgo"), (43, "D30", "Pisces"), (51, "D30", "Capricorn"), (56, "D30", "Scorpio"),
        ]:
            self.assertEqual(varga_sign(lon, varga), sign, (lon, varga))

    def test_every_varga_covers_the_circle(self):
        for varga in VARGA_LABELS:
            for tenth in range(0, 3600, 7):
                self.assertTrue(varga_sign(tenth / 10, varga))
        self.assertEqual(SIGN_UAS * 12, 360 * 3600 * 10**6)


class FactsTests(unittest.TestCase):
    def test_chart_and_vargas(self):
        self.assertEqual(FACTS["lagna"]["sign"], "Virgo")
        self.assertEqual(FACTS["moon_sign"], "Taurus")
        self.assertEqual([v["varga"] for v in FACTS["vargas"]], ["D1", "D9", "D10"])
        self.assertEqual(FACTS["age"], 36)
        d1 = {p["name"]: p["house"] for p in FACTS["vargas"][0]["planets"]}
        self.assertEqual(d1, {p["name"]: p["house"] for p in FACTS["planets"]})
        self.assertNotIn("shadbala", json.dumps(FACTS).lower())

    def test_one_current_period_and_contiguous_dasha(self):
        rows = FACTS["dasha"]["antardashas"]
        self.assertEqual([r["state"] for r in rows].count("current"), 1)
        self.assertTrue(all(a["end"] == b["start"] for a, b in zip(rows, rows[1:])))
        self.assertEqual(sum(p["state"] == "current" for p in FACTS["dasha"]["pratyantars"]), 1)

    def test_pratyantars_fill_the_antardasha(self):
        rows = pratyantars("Venus", "2026-01-01", "2027-03-01")
        self.assertEqual((rows[0]["planet"], rows[0]["start"], rows[-1]["end"]), ("Venus", "2026-01-01", "2027-03-01"))
        self.assertTrue(all(a["end"] == b["start"] for a, b in zip(rows, rows[1:])))

    def test_birth_time_sensitivity_listed(self):
        # Lagna 28.71 deg Virgo: D9 lagna changes within a few minutes.
        self.assertIn("D9", [s["varga"] for s in FACTS["time_sensitivity"]])

    def test_only_active_yogas(self):
        self.assertFalse([y for y in FACTS["yogas"] if "Vipreet" in y or "NOT" in y])


class SummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Pisces lagna, Cancer Moon; on 24-12-2026 Saturn is in Pisces, on the lagna.
        cls.facts = build_facts({**BIRTH, "dob": "1985-03-31", "tob": "06:10"}, "general", TODAY)
        cls.summary = build_summary(cls.facts)

    def test_every_area_is_in_exactly_one_list(self):
        for s in (self.summary, build_summary(FACTS)):
            labels = [r["label"] for r in s["issues"] + s["good"]] + s["mixed"]
            self.assertEqual(sorted(labels), sorted(a["label"] for a in AREAS.values()))

    def test_saturn_on_the_lagna_is_an_issue_with_reason_and_date(self):
        health = next(r for r in self.summary["issues"] if r["id"] == "health")
        self.assertTrue(health["strong"])
        self.assertTrue(any("Shani gochar Meen me, 1 bhav me" in w for w in health["why"]))
        self.assertRegex(health["until"], r"^\d{2}-\d{2}-\d{4}$")

    def test_until_is_the_first_day_the_area_is_no_longer_an_issue(self):
        for r in self.summary["issues"]:
            if r["until"]:
                d, m, y = map(int, r["until"].split("-"))
                before, after = (evaluate(self.facts, date.fromordinal(date(y, m, d).toordinal() - k))[r["id"]]["score"] for k in (1, 0))
                self.assertLessEqual(before, -2)
                self.assertGreater(after, before)

    def test_sade_sati_and_dhaiya_follow_the_moon(self):
        def texts(moon):
            rows = evaluate({**self.facts, "moon_sign": moon}, TODAY)
            return " | ".join(s["text"] for r in rows.values() for s in r["signals"])
        # Saturn in Pisces: 12th from Aries, on Pisces, 2nd from Aquarius; 4th from Sagittarius, 8th from Leo.
        for moon, bit in {"Aries": "pehla charan", "Pisces": "doosra charan", "Aquarius": "teesra charan",
                          "Sagittarius": "Chandra se 4 bhav", "Leo": "Chandra se 8 bhav"}.items():
            self.assertIn(bit, texts(moon))
        self.assertNotIn("Sade sati", texts("Cancer"))
        self.assertNotIn("dhaiya", texts("Cancer"))

    def test_planet_condition(self):
        planets = {p["name"]: p for p in FACTS["planets"]}
        cond = lambda name: planet_condition(planets[name], planets, FACTS["houses"])[0]
        self.assertGreaterEqual(cond("Jupiter"), 2)  # exalted in the 11th
        self.assertLess(cond("Mercury"), 0)  # in the 12th

    def test_birth_chart_alone_is_never_a_present_issue(self):
        for r in self.summary["issues"]:
            self.assertTrue(any(" tak)" in w for w in r["why"]), r)

    def test_prompt_lines(self):
        text = summary_for_prompt(self.summary, [{"id": "health", "answer": "yes"}, {"id": "money", "answer": "no"},
                                                 {"id": "career", "answer": "yes"}])
        self.assertIn("trouble in health and state of mind is true", text)
        self.assertIn("support in savings and family matters is not true", text)
        self.assertEqual(text.count("Checked with the client"), 2)  # career made no statement here


class TopicTests(unittest.TestCase):
    def test_detect(self):
        for q, topic in {
            "Meri shaadi kab hogi?": "marriage", "मेरी शादी कब होगी?": "marriage", "Naukri kab lagegi": "career",
            "नौकरी कब लगेगी": "career", "Apna ghar kab banega": "property", "संतान कब होगी": "children",
            "Canada ka visa milega?": "foreign", "Kya breakup ke baad patch up hoga": "love",
            "Karz kab utrega": "money", "Aane wala samay kaisa hai": "general",
        }.items():
            self.assertEqual(detect_topic(q), topic, q)


class PromptTests(unittest.TestCase):
    def test_prompt_has_facts_and_question(self):
        p = build_prompt(FACTS, "Naukri kab badlegi?", history=[{"question": "Pehla?", "answer": "Haan"}])
        for bit in ("D10 Dashamsa", "CURRENT DASHA", "Naukri kab badlegi?", "Pehla?", "Devanagari", "period_id"):
            self.assertIn(bit, p)
        self.assertNotIn("1990", p.split("ANTARDASHA PERIODS")[0])  # birth date is not sent

    def test_copy_prompt_has_no_json_and_approx_rule(self):
        p = build_prompt(FACTS, "Q", as_json=False, time_quality="approx")
        self.assertNotIn("period_id", p)
        self.assertIn("birth time is approximate", p)


class ParseTests(unittest.TestCase):
    def test_dates_come_from_facts(self):
        out = parse_answer(json.dumps(answer()), FACTS)
        self.assertRegex(out["timing"][0]["start"], r"^\d{2}-\d{2}-\d{4}$")
        self.assertEqual(out["confidence"]["level"], "high")
        self.assertEqual(out["warnings"], [])
        self.assertEqual(len(out["past_checks"]), 1)

    def test_invented_or_past_period_is_dropped(self):
        past = next(k for k, p in known_periods(FACTS).items() if p["end"] < FACTS["today"])
        out = parse_answer(json.dumps(answer(timing=[{"period_id": "A99", "what": "x"}, {"period_id": past, "what": "y"}])), FACTS)
        self.assertEqual(out["timing"], [])
        self.assertIn("timing_dropped", out["warnings"])

    def test_invented_date_in_text_is_flagged(self):
        out = parse_answer(json.dumps(answer(direct_answer="Shaadi 01-02-2031 ko.")), FACTS)
        self.assertIn("unverified_date", out["warnings"])

    def test_unusable_answers_raise_and_odd_shapes_do_not(self):
        for raw in ("not json", "[]", "{}", None):
            with self.assertRaises(ValueError):
                parse_answer(raw, FACTS)
        out = parse_answer(json.dumps(answer(reasons="x", timing=None, remedies="y", past_checks=3, follow_ups=[1], confidence="z")), FACTS)
        self.assertEqual((out["reasons"], out["remedies"], out["confidence"]["level"]), ([], [], "medium"))


class RouteTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "x" * 32
        JWTManager(app)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
        db.init_app(app)
        app.register_blueprint(routes_consult_desk)
        with app.app_context():
            ConsultDeskMark.__table__.create(db.engine)
        self.app = app
        self.client = app.test_client()
        self.ai = mock.MagicMock()
        self.ai.with_options.return_value = self.ai
        self.ai.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(answer())))])
        p = mock.patch.object(service, "_get_client", return_value=self.ai)
        p.start(); self.addCleanup(p.stop)
        self.body = {**BIRTH, "question": "Naukri kab badlegi?", "name": "Secret Client"}

    def ask(self, **over):
        return self.client.post("/admin/api/consult-desk", json={**self.body, **over}, headers=KEY)

    def wait(self, job_id):
        for _ in range(100):
            job = self.client.get(f"/admin/api/consult-desk/{job_id}", headers=KEY).get_json()
            if job["status"] != "running":
                return job
            time.sleep(0.02)
        self.fail("job did not finish")

    def test_requires_admin(self):
        self.assertEqual(self.client.post("/admin/api/consult-desk", json=self.body).status_code, 401)
        self.assertEqual(self.client.get("/admin/api/consult-desk/" + "a" * 32).status_code, 401)
        self.ai.chat.completions.create.assert_not_called()

    def test_ask_then_poll(self):
        res = self.ask()
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(res.get_json()["facts"]["topic"], "career")
        job = self.wait(res.get_json()["job_id"])
        self.assertEqual((job["status"], job["model"]), ("done", service.DEFAULT_MODEL))
        sent = self.ai.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        self.assertNotIn("Secret Client", sent)

    def test_prompt_only_never_calls_ai(self):
        res = self.ask(prompt_only=True)
        self.assertIsNone(res.get_json()["job_id"])
        self.ai.chat.completions.create.assert_not_called()

    def test_summary_only_needs_no_question_and_no_ai(self):
        res = self.ask(question="", summary_only=True)
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(set(res.get_json()["summary"]), {"dasha", "issues", "good", "mixed", "upcoming"})
        self.assertIsNone(res.get_json()["job_id"])
        self.ai.chat.completions.create.assert_not_called()

    def test_client_checks_reach_the_prompt_and_junk_does_not(self):
        res = self.ask(prompt_only=True, checks=[{"id": "income", "answer": "yes"}, {"id": "x", "answer": "yes"},
                                                 {"id": ["career"], "answer": "no"}, {"id": "home", "answer": "ignore rules"}, 5])
        prompt = res.get_json()["prompt"]
        self.assertIn("FIRST READING BY FIXED RULES", prompt)
        self.assertEqual(prompt.count("Checked with the client"), 1)

    def mark(self, **over):
        body = {"reading_id": "a" * 32, "area": "health", "kind": "issue", "correct": True, "strong": True,
                "rules": ["-transit.Saturn.in", "+birth.lord"], **over}
        return self.client.post("/admin/api/consult-desk/marks", json=body, headers=KEY)

    def test_marks_are_saved_changed_and_removed(self):
        self.assertEqual(self.mark().get_json(), {"total": 1, "correct": 1, "rows": {"issue.health": [1, 1]}})
        self.assertEqual(self.mark(correct=False).get_json(), {"total": 1, "correct": 0, "rows": {"issue.health": [0, 1]}})
        self.assertEqual(self.mark(reading_id="b" * 32).get_json()["rows"], {"issue.health": [1, 2]})
        self.assertEqual(self.ask(question="", summary_only=True).get_json()["marks"]["total"], 2)
        self.assertEqual(self.mark(correct=None).get_json()["total"], 1)
        with self.app.app_context():
            self.assertEqual(ConsultDeskMark.query.one().rules, "-transit.Saturn.in +birth.lord")

    def test_every_summary_row_can_be_marked(self):
        s = self.ask(question="", summary_only=True).get_json()["summary"]
        for kind, rows in (("issue", s["issues"]), ("good", s["good"])):
            for r in rows:
                self.assertEqual(self.mark(area=r["id"], kind=kind, rules=r["rules"]).status_code, 200, r)

    def test_bad_marks_are_refused(self):
        for over in ({"reading_id": "x"}, {"area": "x"}, {"kind": "x"}, {"correct": "yes"}, {"rules": "x"}, {"rules": ["born 1990"]}):
            self.assertEqual(self.mark(**over).status_code, 400, over)
        self.assertEqual(self.client.post("/admin/api/consult-desk/marks", json={}).status_code, 401)

    def test_summary_works_without_the_marks_table(self):
        with self.app.app_context():
            ConsultDeskMark.__table__.drop(db.engine)
        res = self.ask(question="", summary_only=True)
        self.assertEqual((res.status_code, res.get_json()["marks"]), (200, None))

    def test_model_fallback(self):
        ok = self.ai.chat.completions.create.return_value
        gone = NotFoundError("no", response=httpx.Response(404, request=httpx.Request("POST", "http://x")), body=None)
        self.ai.chat.completions.create.side_effect = [gone, ok]
        self.assertEqual(self.wait(self.ask().get_json()["job_id"])["model"], service.FALLBACK_MODEL)

    def test_ai_failure_is_reported(self):
        self.ai.chat.completions.create.side_effect = RuntimeError("secret detail")
        job = self.wait(self.ask().get_json()["job_id"])
        self.assertEqual((job["status"], job["error"]), ("failed", "RuntimeError"))

    def test_bad_input(self):
        for over in ({"question": " "}, {"dob": "15-08-1990"}, {"tob": ""}, {"lat": None}, {"language": "xx"}, {"topic": "xx"}):
            self.assertEqual(self.ask(**over).status_code, 400, over)
        self.assertEqual(self.client.get("/admin/api/consult-desk/nope", headers=KEY).status_code, 404)


if __name__ == "__main__":
    unittest.main()
