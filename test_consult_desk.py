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

from modules.consult_desk import mail, service
from modules.consult_desk.facts import build_facts, known_periods, pratyantars
from modules.consult_desk.prompt import build_prompt, build_reading_prompt, parse_answer, parse_reading
from modules.consult_desk.topics import detect_topic
from modules.consult_desk.vargas import SIGN_UAS, VARGA_LABELS, varga_sign
from routes.routes_consult_desk import routes_consult_desk

KEY = {"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]}
BIRTH = {"dob": "1990-08-15", "tob": "10:30", "lat": 28.6139, "lng": 77.209}
TODAY = date(2026, 12, 24)
FACTS = build_facts(BIRTH, "career", TODAY)


def answer(**over):
    return {"say_to_client": "Naukri badlegi, {A9.end} ke baad.", "planetary_reason": "Dashmesh barahve bhav me.",
            "vedic_rule": "Dashmesh barahve me ho to badlav deri se hota hai.", **over}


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

    def test_the_last_five_months_are_covered(self):
        start = "2026-07-27"
        rows = FACTS["dasha"]["pratyantars"]
        self.assertTrue(rows[0]["start"] <= start < rows[0]["end"])
        self.assertTrue(all(a["end"] == b["start"] for a, b in zip(rows, rows[1:])))
        self.assertGreater(len({r["antardasha"] for r in rows}), 1)  # the antardasha changed on 16-10-2026
        for planet in ("Mars", "Jupiter", "Saturn", "Rahu", "Ketu"):
            stays = [s for s in FACTS["transits"]["stays"] if s["planet"] == planet]
            self.assertLessEqual(stays[0]["start"], start, planet)
            self.assertEqual([s["start"] for s in stays], sorted(s["start"] for s in stays))
            self.assertEqual([s["state"] for s in stays].count("current"), 1)

    def test_dasha_tree_runs_from_birth_without_gaps(self):
        tree = FACTS["dasha"]["tree"]
        antars = [a for m in tree for a in m["antardashas"]]
        praty = [p for a in antars for p in a["pratyantars"]]
        for rows in (tree, antars, praty):
            self.assertEqual(rows[0]["start"], BIRTH["dob"])
            self.assertTrue(all(a["end"] == b["start"] for a, b in zip(rows, rows[1:])))
            self.assertEqual([r["state"] for r in rows].count("current"), 1)
        now = next(a for a in antars if a["state"] == "current")
        self.assertEqual(now["end"], FACTS["dasha"]["current"]["end"])

    def test_more_topics_add_only_their_charts(self):
        facts = build_facts(BIRTH, "career", TODAY, more_topics=("property", "career"))
        self.assertEqual([v["varga"] for v in facts["vargas"]], ["D1", "D9", "D10", "D4"])

    def test_pratyantars_fill_the_antardasha(self):
        rows = pratyantars("Venus", "2026-01-01", "2027-03-01")
        self.assertEqual((rows[0]["planet"], rows[0]["start"], rows[-1]["end"]), ("Venus", "2026-01-01", "2027-03-01"))
        self.assertTrue(all(a["end"] == b["start"] for a, b in zip(rows, rows[1:])))

    def test_birth_time_sensitivity_listed(self):
        # Lagna 28.71 deg Virgo: D9 lagna changes within a few minutes.
        self.assertIn("D9", [s["varga"] for s in FACTS["time_sensitivity"]])

    def test_only_active_yogas(self):
        self.assertFalse([y for y in FACTS["yogas"] if "Vipreet" in y or "NOT" in y])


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
        for bit in ("D10 Dashamsa", "CURRENT DASHA", "Naukri kab badlegi?", "Pehla?", "Devanagari", "planetary_reason", "vedic_rule", "{A3.end}"):
            self.assertIn(bit, p)
        self.assertNotIn("1990", p.split("ANTARDASHA PERIODS")[0])  # birth date is not sent

    def test_copy_prompt_has_no_json_and_approx_rule(self):
        p = build_prompt(FACTS, "Q", as_json=False, time_quality="approx")
        self.assertNotIn("planetary_reason", p)
        self.assertNotIn("in braces", p)
        self.assertIn("birth time is approximate", p)


class ParseTests(unittest.TestCase):
    def test_dates_come_from_facts(self):
        d, m, y = known_periods(FACTS)["A9"]["end"].split("-")[::-1]
        out = parse_answer(json.dumps(answer(planetary_reason="Ek.\n\n{ T5.start } se.")), FACTS)
        self.assertEqual(set(out), {"say_to_client", "planetary_reason", "vedic_rule", "warnings"})
        self.assertIn(f"{d}-{m}-{y} ke baad", out["say_to_client"])
        self.assertRegex(out["planetary_reason"], r"^Ek\. \d{2}-\d{2}-\d{4} se\.$")
        self.assertEqual(out["warnings"], [])

    def test_a_date_written_by_the_ai_is_flagged_unless_it_is_in_the_facts(self):
        for text, flagged in (("Shaadi 2031 me.", True), ("Shaadi 01-02-2031 ko.", True), ("16-10-2026 se.", False)):
            out = parse_answer(json.dumps(answer(say_to_client=text)), FACTS)
            self.assertEqual(out["warnings"], ["unverified_date"] if flagged else [], text)

    def test_unusable_answers_raise(self):
        for over in ({"say_to_client": ""}, {"planetary_reason": 5}, {"vedic_rule": None}, {"say_to_client": "{A99.end} tak"}, {"say_to_client": "{A9} tak"}):
            with self.assertRaises(ValueError):
                parse_answer(json.dumps(answer(**over)), FACTS)
        for raw in ("not json", "[]", "{}", None):
            with self.assertRaises(ValueError):
                parse_answer(raw, FACTS)
            with self.assertRaises(ValueError):
                parse_reading(raw, FACTS)


class ReadingTests(unittest.TestCase):
    def test_prompt_asks_for_the_last_months_not_the_nature(self):
        p = build_reading_prompt(FACTS, "en", "female", "approx")
        for bit in ("27-07-2026 to 24-12-2026", "Do not describe their nature", "D9 Navamsa", "CURRENT DASHA", "[past]",
                    "Client gender: female", "birth time is approximate", "simple spoken English"):
            self.assertIn(bit, p)

    def test_one_paragraph(self):
        out = parse_reading(json.dumps({"paragraph": "Pehla.\n\nYe {A9.end} tak."}), FACTS)
        self.assertRegex(out["paragraph"], r"^Pehla\. Ye \d{2}-\d{2}-\d{4} tak\.$")


class RouteTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "x" * 32
        JWTManager(app)
        app.register_blueprint(routes_consult_desk)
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

    def test_reading_needs_no_question(self):
        self.ai.chat.completions.create.return_value.choices[0].message.content = json.dumps(
            {"paragraph": "Kaam ka dabav {A9.end} tak."})
        res = self.ask(question="", reading=True)
        self.assertEqual(res.status_code, 200, res.get_json())
        job = self.wait(res.get_json()["job_id"])
        self.assertEqual(job["status"], "done")
        self.assertRegex(job["answer"]["paragraph"], r"\d{2}-\d{2}-\d{4} tak")
        sent = self.ai.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        self.assertIn("last 4 to 5 months", sent)
        self.assertNotIn("Secret Client", sent)

    def test_pdf(self):
        body = {**BIRTH, "name": "Ramesh <b>Sharma", "place": "New Delhi", "reading": "एक पैरा।",
                "turns": [{"question": "Naukri?", "topic": "property", **answer()}, {"topic": "xx"}, 5]}
        url = "/admin/api/consult-desk/pdf"
        for language in ("hi", "hinglish", "en"):
            res = self.client.post(url, json={**body, "language": language}, headers=KEY)
            self.assertEqual((res.status_code, res.mimetype, res.data[:5]), (200, "application/pdf", b"%PDF-"))
        self.assertEqual(self.client.post(url, json={**BIRTH}, headers=KEY).status_code, 200)
        self.assertEqual(self.client.post(url, json=body).status_code, 401)
        for bad in ({**body, "dob": "15-08-1990"}, {**body, "language": "xx"}, []):
            self.assertEqual(self.client.post(url, json=bad, headers=KEY).status_code, 400)
        self.ai.chat.completions.create.assert_not_called()

    def test_email(self):
        url = "/admin/api/consult-desk/email"
        body = {**BIRTH, "name": "Ramesh Sharma", "email": " ramesh@example.com ", "turns": [{"question": "Naukri?", **answer()}]}
        with mock.patch.object(mail, "_smtp_send") as send, mock.patch.dict(os.environ, {"SENDER_EMAIL": "reports@example.com"}):
            for language in ("hi", "hinglish", "en"):
                res = self.client.post(url, json={**body, "language": language}, headers=KEY)
                self.assertEqual(self.wait(res.get_json()["job_id"]), {"status": "done", "answer": True})
                msg = send.call_args.args[0]
                self.assertEqual(msg["To"], "ramesh@example.com")
                self.assertIn("Ramesh Sharma", msg.get_body(("plain",)).get_content())
                pdf = next(msg.iter_attachments())
                self.assertRegex(pdf.get_filename(), r"^Jyotish-Consultation-\d{2}-\d{2}-\d{4}\.pdf$")
                self.assertTrue(pdf.get_content().startswith(b"%PDF-"))
            send.side_effect = OSError("smtp down")
            job = self.wait(self.client.post(url, json=body, headers=KEY).get_json()["job_id"])
            self.assertEqual(job, {"status": "failed", "error": "OSError"})
            send.reset_mock()
            for email in ("", "x", "a@b", "a@b.com, c@d.com", "a@b.com\nBcc: c@d.com", "A <a@b.com>", "a@b..com", None):
                self.assertEqual(self.client.post(url, json={**body, "email": email}, headers=KEY).status_code, 400, email)
            self.assertEqual(self.client.post(url, json={**body, "tob": ""}, headers=KEY).status_code, 400)
            self.assertEqual(self.client.post(url, json=[], headers=KEY).status_code, 400)
            self.assertEqual(self.client.post(url, json=body).status_code, 401)
            send.assert_not_called()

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
