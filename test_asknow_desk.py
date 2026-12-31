"""Ask Now on the Consult Desk's facts: switch, prompt, dates, failures, admin comparison (no network, no DB)."""
import json
import os
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")
os.environ.setdefault("FCM_SERVICE_ACCOUNT_JSON", '{"project_id": "local-test"}')
os.environ.setdefault("ADMIN_BRIDGE_SECRET", "test-bridge-secret-123456789012345")
os.environ.pop("REDIS_URL", None)
os.environ.pop("ASKNOW_DESK_ENGINE", None)

from flask import Flask
from flask_jwt_extended import JWTManager

from modules.consult_desk.facts import dmy, known_periods
from modules.consult_desk.topics import detect_topic
from modules.services import asknow_desk, chat_engine
from routes.routes_consult_desk import routes_consult_desk

KEY = {"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]}
BIRTH = {"name": "T", "dob": "1990-08-15", "tob": "10:30", "pob": "Delhi", "lat": 28.6139, "lng": 77.209}
QUESTION = "Meri naukri kab lagegi?"
CATEGORIES = ["Job & Career", "Other"]
FACTS = asknow_desk.facts_for(BIRTH, QUESTION)
NEXT = next(a for a in FACTS["dasha"]["antardashas"] if a["state"] == "future")


def reply(**over):
    return json.dumps({"say_to_client": f"Naukri {{{NEXT['id']}.start}} ke baad lagegi.", "language": "hinglish",
                       "planetary_reason": "Dashmesh ki dasha hai.", "concern_category": "Job & Career", **over})


class FakeClient:
    def __init__(self, content="", error=None):
        self.content, self.error, self.calls, self.options = content, error, [], None
        self.chat = SimpleNamespace(completions=self)

    def with_options(self, **options):
        self.options = options
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


def ask(client, on="true"):
    with mock.patch.dict(os.environ, {"ASKNOW_DESK_ENGINE": on}), mock.patch.object(chat_engine, "_client", client), \
            mock.patch.object(chat_engine, "get_active_category_names", return_value=CATEGORIES):
        return chat_engine.chat_engine(BIRTH, QUESTION)


class DeskEngineTests(unittest.TestCase):
    def test_off_by_default(self):
        client = FakeClient('{"answer": "purana", "concern_category": "Other"}')
        self.assertEqual(ask(client, "")["answer"], "purana")
        self.assertIn("DASHA REFERENCE", client.calls[0]["messages"][-1]["content"])

    def test_the_code_fills_in_the_date(self):
        client = FakeClient(reply())
        out = ask(client)
        self.assertIn(f"Naukri {dmy(NEXT['start'])} ke baad", out["answer"])
        self.assertNotIn("Dashmesh", out["answer"])  # the full reason is only for our check
        self.assertTrue(out["answer"].endswith(asknow_desk.DISCLAIMER))  # the app translates exactly this line
        self.assertEqual(out["concern_category"], "Job & Career")
        self.assertEqual(client.options, {"timeout": 20, "max_retries": 0})
        json.dumps(out)  # stored as the replay of an answered question

    def test_prompt_has_the_desk_facts(self):
        prompt = asknow_desk.build_app_prompt(FACTS, QUESTION, CATEGORIES)
        for text in ("D9", "D10", "ANTARDASHA PERIODS", "PLANET STAYS", "Topic: career", QUESTION, "Job & Career, Other"):
            self.assertIn(text, prompt)

    def test_answer_is_about_this_chart_only(self):
        """Owner's rule: since when, why in this chart, until when; never "because of Saturn" as everybody writes."""
        for short in (True, False):
            prompt = asknow_desk.build_app_prompt(FACTS, QUESTION, CATEGORIES, short)
            for text in (asknow_desk.CAUSE, *asknow_desk.UNTOLD, "until when this phase can last"):
                self.assertIn(text, prompt)
        free = asknow_desk.build_now_prompt(FACTS, QUESTION, CATEGORIES, True)
        for text in (asknow_desk.CAUSE, *asknow_desk.UNTOLD, "Do not say anything about the future"):
            self.assertIn(text, free)

    def test_somebody_who_is_not_named_is_a_love_question(self):
        for q in ("Usse baat kyu nahi hoti?", "उससे बात क्यों नहीं होती?", "Wo mujhse baat kyu nahi karta", "Kya wo wapas aayega?",
                  "Why is he ignoring me?", "Will she come back?"):
            self.assertEqual(detect_topic(q), "love", q)
        for q, topic in {"Boss mujhse naraz kyu hai": "career", "Uska paisa kab wapas aayega": "money", "Mann kyu nahi lagta": "general",
                         "Mera man kharab he": "general", "What about other things": "general"}.items():
            self.assertEqual(detect_topic(q), topic, q)
        facts = asknow_desk.facts_for(BIRTH, "Mann kyu nahi lagta")
        self.assertEqual(facts["topic"], "present")
        self.assertIn("names no clear matter", asknow_desk.build_app_prompt(facts, "Mann kyu nahi lagta", CATEGORIES, True))

    def test_no_period_id_reaches_the_person(self):
        """31-12-2026: an answer read "Yeh A7.start se bani"."""
        text, _ = asknow_desk.parse_app_answer(reply(say_to_client=f"Yeh {NEXT['id']}.start se theek hoga."), FACTS, CATEGORIES)
        self.assertIn(f"Yeh {dmy(NEXT['start'])} se theek", text)
        with self.assertRaises(ValueError):
            asknow_desk.parse_app_answer(reply(say_to_client=f"Yeh {NEXT['id']} me theek hoga."), FACTS, CATEGORIES)
        with self.assertRaises(ValueError):
            asknow_desk.check_past(reply(say_to_client=f"{NEXT['id']}.end tak"), FACTS)

    def test_each_matter_has_its_own_times(self):
        """Five answers with the same two dates do not look like five answers."""
        lists = {}
        for q in ("Meri naukri kab lagegi?", "Usse baat kyu nahi hoti?", "Mera ghar kab banega?", "Paisa kyu nahi tikta?"):
            facts = asknow_desk.facts_for(BIRTH, q)
            lists[q] = asknow_desk.matter_times(facts)
            known = known_periods(facts)
            today = facts["today"]
            since = lists[q][1:lists[q].index("Until when, or from when it changes:")]
            for line in since:
                for m in asknow_desk.PERIOD_ID.finditer(line):
                    self.assertLessEqual(known[m[1]][m[2]], today)
            self.assertIn(lists[q][0], asknow_desk.build_app_prompt(facts, q, CATEGORIES, True))
        self.assertEqual(len({tuple(v) for v in lists.values()}), 4)
        self.assertEqual(asknow_desk.matter_times(asknow_desk.facts_for(BIRTH, "Mann kyu nahi lagta")), [])

    def test_planet_names_fit_the_language(self):
        for language, said, shown in (("hi", "काम में Shukra का सहारा है", "काम में शुक्र का सहारा है"),
                                      ("en", "Budh rules your work while Shani presses", "Mercury rules your work while Saturn presses"),
                                      ("hinglish", "Venus ka sahara hai, guruvar ko", "Shukra ka sahara hai, guruvar ko")):
            text, _ = asknow_desk.parse_app_answer(reply(say_to_client=said, language=language), FACTS, CATEGORIES)
            self.assertIn(shown, text)

    def test_the_same_question_has_the_same_strongest_time(self):
        facts = asknow_desk.facts_for(BIRTH, "Meri shaadi kab hogi?")
        periods = known_periods(facts)
        times = asknow_desk.best_times(facts)
        self.assertEqual(times, asknow_desk.best_times(asknow_desk.facts_for(BIRTH, "मेरी शादी कब होगी?")))
        spans = []
        for start, end in times:
            (name, edge), (last, last_edge) = (start or "now.start").split("."), end.split(".")
            spans.append((periods[name][edge] if start else facts["today"], periods[last][last_edge]))
        self.assertTrue(spans)
        for start, end in spans:
            self.assertLessEqual(facts["today"], start)
            self.assertLess(start, end)
        if len(spans) == 2:
            self.assertTrue(spans[0][1] < spans[1][0] or spans[1][1] < spans[0][0])
        self.assertIn("{" + times[0][1] + "}", asknow_desk.build_app_prompt(facts, "Meri shaadi kab hogi?", CATEGORIES, True))
        for q in ("Meri sehat kab theek hogi?", "Court case kab khatam hoga?", "Mann kyu nahi lagta"):
            self.assertEqual(asknow_desk.best_times(asknow_desk.facts_for(BIRTH, q)), [], q)

    def test_old_app_versions_get_the_quick_prompt(self):
        client = FakeClient(reply())
        ask(client)
        self.assertNotIn(asknow_desk.UNTOLD[0], client.calls[0]["messages"][-1]["content"])

    def test_unusable_answers_and_errors_raise(self):
        """Raising is what gives the question back to the user."""
        for client in (FakeClient("not json"), FakeClient(reply(say_to_client="")), FakeClient(reply(say_to_client="{A999.end}")),
                       FakeClient(error=RuntimeError("down"))):
            with self.assertRaises((ValueError, RuntimeError)):
                ask(client)

    def test_unknown_category_and_language(self):
        text, category = asknow_desk.parse_app_answer(reply(concern_category="X", language="fr"), FACTS, CATEGORIES)
        self.assertIsNone(category)
        self.assertTrue(text.endswith(asknow_desk.DISCLAIMER))

    def test_roman_answer_has_no_devanagari_ordinal(self):
        text, _ = asknow_desk.parse_app_answer(reply(say_to_client="Guru ka 11वें bhav se sahyog"), FACTS, CATEGORIES)
        self.assertIn("11ve bhav", text)

    def test_language_of_the_answer(self):
        for q in ("When will I meet my love?", "Will he come back to me", "What is on my mind these days?"):
            self.assertIn("is in English", asknow_desk.language_rule(q))
            self.assertIn("is in English", asknow_desk.build_app_prompt(FACTS, q, CATEGORIES))
        for q in ("Meri love life kab theek hogi", "job kab milegi", "मेरी शादी कब होगी?", "Kab?", "do number ka paisa kab milega", "मेरा love is ठीक?"):
            roman = not any("\u0900" <= c <= "\u097f" for c in q)
            self.assertIn("Roman letters only" if roman else "language and script of the question", asknow_desk.language_rule(q))
        self.assertTrue(asknow_desk.wrong_script("Usse baat kyu nahi hoti?", "उससे बात"))
        self.assertFalse(asknow_desk.wrong_script("उससे baat kyu nahi hoti?", "उससे बात"))
        self.assertFalse(asknow_desk.wrong_script("Usse baat kyu nahi hoti?", "Usse baat"))

    def test_same_facts_on_many_threads(self):
        births = [{**BIRTH, "dob": f"19{70 + i}-0{1 + i % 9}-1{i % 9}", "tob": f"{i:02}:15"} for i in range(16)]
        serial = [asknow_desk.facts_for(b, QUESTION) for b in births]
        out = [None] * 16
        threads = [threading.Thread(target=lambda i=i: out.__setitem__(i, asknow_desk.facts_for(births[i], QUESTION)))
                   for i in range(16)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        for a, b in zip(serial, out):
            self.assertEqual({k: a[k] for k in a if k != "transits"}, {k: b[k] for k in b if k != "transits"})
            self.assertEqual(a["transits"]["stays"], b["transits"]["stays"])

    def test_the_hard_phase_never_lasts_into_the_good_time(self):
        """Four of ten live answers said "strongest until X" and "it opens after X" together (31-12-2026)."""
        for q in ("मेरी शादी कब होगी?", "नौकरी कब मिलेगी?", "प्रमोशन कब होगा?", "क्या विदेश जाने का योग है?",
                  "संतान कब होगी?", "पैसों की तंगी कब दूर होगी?"):
            facts = asknow_desk.facts_for(BIRTH, q)
            periods, windows = asknow_desk.known_periods(facts), asknow_desk.best_times(facts)
            self.assertNotEqual(facts["topic"], "present", q)
            self.assertTrue(windows, q)
            start = windows[0][0]
            opens = periods[start.split(".")[0]][start.split(".")[1]] if start else facts["today"]
            until = "\n".join(asknow_desk.matter_times(facts)).split("Until when")[1]
            for m in asknow_desk.PERIOD_ID.finditer(until):
                self.assertLessEqual(periods[m[1] or m[3]][m[2] or m[4]], opens, q)
            rule = "\n".join(asknow_desk._best_times_text(facts))
            self.assertIn("never longer" if start else "already running", rule)


class AdminComparisonTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "x" * 32
        JWTManager(app)
        app.register_blueprint(routes_consult_desk)
        self.http = app.test_client()

    def post(self, headers=KEY, **over):
        return self.http.post("/admin/api/consult-desk/asknow-test", headers=headers,
                              json={**BIRTH, "question": QUESTION, "engine": "new", **over})

    def test_guard_and_checks(self):
        self.assertIn(self.post(headers={}).status_code, (401, 403))
        for bad in ({"engine": "x"}, {"question": ""}, {"dob": "x"}):
            self.assertEqual(self.post(**bad).status_code, 400)

    def test_each_engine(self):
        for engine, content, expected in (("old", '{"answer": "purana"}', "purana"), ("new", reply(), "Naukri"),
                                          ("new_big", reply(), "Naukri")):
            with mock.patch.object(chat_engine, "_client", FakeClient(content)), \
                    mock.patch.object(chat_engine, "get_active_category_names", return_value=CATEGORIES):
                job_id = self.post(engine=engine).get_json()["job_id"]
                for _ in range(100):
                    job = self.http.get(f"/admin/api/consult-desk/{job_id}", headers=KEY).get_json()
                    if job["status"] != "running":
                        break
                    time.sleep(0.05)
            self.assertEqual(job["status"], "done", engine)
            self.assertIn(expected, job["answer"]["text"])


if __name__ == "__main__":
    unittest.main()
