"""Ek Sawal Challenge: login by code, one free past answer, pack, payment. Needs a local/test PostgreSQL DATABASE_URL."""
import json
import os
import re
import threading
import time
import unittest
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SECRET_KEY", "test-secret-1234567890")
os.environ.setdefault("ADMIN_BRIDGE_SECRET", "test-bridge-secret-123456789012345")
os.environ.pop("REDIS_URL", None)
for name in ("ASKNOW_ONE_FREE", "ASKNOW_DESK_ENGINE", "ASK_FREE_DAILY_LIMIT", "ASK_CODE_DAILY_LIMIT"):
    os.environ.pop(name, None)

from app import app
from extensions import db
from flask_jwt_extended import create_access_token
from models import Order
from modules.ask_question import free_once, funnel, service, streak, web_login
from modules.ask_question.models import AskFreeUse, AskStreak, AskVisitStep
from modules.auth.models import User
from modules.models_asknow_request import AskNowRequest
from modules.models_chat_pack import ChatPack
from modules.reviews import rate_limit
from modules.services import asknow_desk, chat_pack_service

BIRTH = {"dob": "1990-08-15", "tob": "10:30", "lat": 28.6139, "lng": 77.209}
QUESTION = "Meri naukri me itni dikkat kyun aayi?"
PAST_FACTS = asknow_desk.facts_for(BIRTH, QUESTION, past_only=True)
FULL_FACTS = asknow_desk.facts_for(BIRTH, QUESTION)
PAST = next(a for a in PAST_FACTS["dasha"]["antardashas"] if a["state"] == "past")
NOW = next(a for a in PAST_FACTS["dasha"]["antardashas"] if a["state"] == "current")


def ai(text, **over):
    return json.dumps({"say_to_client": text, "planetary_reason": "Shani ki dasha.", "language": "hinglish",
                       "concern_category": "Job & Career", "asks_future": False, **over})


GOOD = ai(f"{{{PAST['id']}.start}} se kaam ruka.")
FUTURE = ai(f"{{{NOW['id']}.end}} ke baad naukri milegi.")


class AskTests(unittest.TestCase):
    def setUp(self):
        rate_limit.reset_memory_for_tests()
        rate_limit._redis_checked, rate_limit._redis_client = True, None
        self.http = app.test_client()
        self.email = f"t.{uuid.uuid4().hex[:12]}@gmail.com"
        self.sent = []
        self.ai_calls = []
        for p in (mock.patch.object(web_login, "send_text_email", lambda *a: self.sent.append(a)),
                  mock.patch("modules.activity_events.service.record_event")):
            p.start()
            self.addCleanup(p.stop)

    def answers(self, *replies, wait=0):
        """The AI gives these replies in turn (the last one again and again)."""
        def complete(prompt, timeout=0):
            self.ai_calls.append(prompt)
            time.sleep(wait)
            reply = replies[min(len(self.ai_calls), len(replies)) - 1]
            if isinstance(reply, Exception):
                raise reply
            return reply, "fake"
        p = mock.patch.object(service.desk, "_complete", complete)
        p.start()
        self.addCleanup(p.stop)

    def login(self, email=None):
        email = email or self.email
        self.assertEqual(self.http.post("/api/ask/code", json={"email": email}).status_code, 200)
        code = re.search(r"\d{6}", self.sent[-1][1])[0]
        r = self.http.post("/api/ask/login", json={"email": email, "code": code})
        self.assertEqual(r.status_code, 200, r.data)
        return {"X-Ask-Token": r.get_json()["token"]}

    def ask(self, headers, request_id=None, **over):
        return self.http.post("/api/ask/question", headers=headers, json={
            "request_id": request_id or uuid.uuid4().hex, "birth": BIRTH, "question": QUESTION, **over})

    def wait(self, headers, request_id):
        for _ in range(300):
            out = self.http.get(f"/api/ask/answer/{request_id}", headers=headers).get_json()
            if out["status"] != "running":
                return out
            time.sleep(0.05)
        self.fail("no answer")

    def ask_and_wait(self, headers, **over):
        request_id = uuid.uuid4().hex
        r = self.ask(headers, request_id, **over)
        self.assertEqual(r.status_code, 202, r.data)
        return self.wait(headers, request_id)

    def user_id(self, headers):
        if "X-Ask-Token" not in headers:
            return self.uid
        with app.app_context():
            return web_login.read_token(headers["X-Ask-Token"])

    def status(self, headers):
        out = self.http.get("/api/ask/status", headers=headers).get_json()
        return out["free_available"], out["remaining"]

    def add_pack(self, headers, questions=5):
        user_id = self.user_id(headers)
        with app.app_context():
            db.session.add(ChatPack(user_id=user_id, amount=99, questions_total=questions, status="success"))
            db.session.commit()

    # --- the open chat
    def test_the_app_chat_goes_into_a_paid_answer_and_is_not_stored(self):
        jwt = self.app_user()
        self.add_pack(jwt)
        self.answers(ai("Haan."))
        chat = [{"question": f"Naukri sawal {i}?", "answer": f"Jawab {i} " + "x" * 2000} for i in range(5)] + ["junk", {"question": 3}]
        out = self.ask_and_wait(jwt, question="Kab?", history=chat[:5])
        self.assertEqual(out["status"], "done")
        prompt = self.ai_calls[0]
        self.assertNotIn("Naukri sawal 1?", prompt)  # only the last three
        for text in ("Naukri sawal 2?", "Jawab 4", "Topic: career", "QUESTION: Kab?"):
            self.assertIn(text, prompt)
        self.assertNotIn("x" * 900, prompt)
        with app.app_context():
            rows = AskNowRequest.query.filter_by(user_id=self.user_id(jwt)).all()
            self.assertEqual(len(rows), 1)
            self.assertNotIn("Naukri sawal", rows[0].response_json)
        # The free one goes first, then every next question costs one, also inside a chat.
        self.assertEqual((out["source"], self.status(jwt)), ("open", (False, 5)))
        self.ask_and_wait(jwt, question="Kab?", history=chat[:5])
        self.assertEqual(self.status(jwt)[1], 4)
        # Broken rows are dropped; without a chat, one word is no question.
        self.assertEqual(self.ask(jwt, question="Kab?", history=chat[5:]).status_code, 400)

    def test_no_chat_in_a_free_answer_or_on_the_website(self):
        chat = [{"question": "Naukri kab?", "answer": "March mein."}]
        self.answers(GOOD, ai("Haan."))
        self.assertEqual(self.ask_and_wait(self.app_user(), history=chat)["source"], "free")
        web = self.login()
        self.add_pack(web)
        self.assertEqual(self.ask_and_wait(web, history=chat)["source"], "pack")
        self.assertEqual(len(self.ai_calls), 2)
        self.assertFalse([p for p in self.ai_calls if "March mein." in p])

    # --- login
    def test_code_login(self):
        self.http.post("/api/ask/code", json={"email": self.email, "language": "en"})
        code = re.search(r"\d{6}", self.sent[-1][1])[0]
        wrong = "111111" if code != "111111" else "222222"
        self.assertEqual(self.http.post("/api/ask/login", json={"email": self.email, "code": wrong}).status_code, 400)
        self.assertEqual(self.http.post("/api/ask/login", json={"email": self.email.upper(), "code": code}).status_code, 200)
        again = self.http.post("/api/ask/login", json={"email": self.email, "code": code})
        self.assertEqual(again.status_code, 400)  # a code works once

    def test_code_guessing_stops(self):
        self.http.post("/api/ask/code", json={"email": self.email})
        code = re.search(r"\d{6}", self.sent[-1][1])[0]
        wrong = "111111" if code != "111111" else "222222"
        for _ in range(web_login.MAX_TRIES):
            self.http.post("/api/ask/login", json={"email": self.email, "code": wrong})
        self.assertEqual(self.http.post("/api/ask/login", json={"email": self.email, "code": code}).status_code, 400)

    def test_code_limits_and_failures(self):
        self.assertEqual(self.http.post("/api/ask/code", json={"email": "x"}).status_code, 400)
        for _ in range(4):
            self.assertEqual(self.http.post("/api/ask/code", json={"email": self.email}).status_code, 200)
        self.assertEqual(self.http.post("/api/ask/code", json={"email": self.email}).status_code, 429)
        with mock.patch.dict(os.environ, {"ASK_CODE_DAILY_LIMIT": "1"}):
            self.assertEqual(self.http.post("/api/ask/code", json={"email": "a" + self.email}).status_code, 503)
        with mock.patch.object(web_login, "send_text_email", side_effect=OSError):
            self.assertEqual(self.http.post("/api/ask/code", json={"email": "b" + self.email}).status_code, 502)

    def test_token_opens_only_this_api(self):
        headers = self.login()
        self.assertEqual(self.http.get("/api/ask/status").status_code, 401)
        self.assertEqual(self.http.get("/api/ask/status", headers={"X-Ask-Token": "forged"}).status_code, 401)
        r = self.http.get("/api/chat/pack/status", headers={"Authorization": f"Bearer {headers['X-Ask-Token']}"})
        self.assertIn(r.status_code, (401, 422))

    def test_same_account_as_the_app(self):
        with app.app_context():
            user = User(email=self.email, provider="firebase", firebase_uid=uuid.uuid4().hex)
            db.session.add(user)
            db.session.commit()
            app_id, jwt = user.id, create_access_token(identity=str(user.id))
        headers = self.login()
        self.assertEqual(self.user_id(headers), app_id)
        self.answers(GOOD)
        self.assertEqual(self.ask_and_wait(headers)["status"], "done")
        r = self.http.get("/api/ask/status", headers={"Authorization": f"Bearer {jwt}"}).get_json()
        self.assertFalse(r["free_available"])  # used on the website = used in the app

    def test_unproven_password_account_is_not_opened(self):
        with app.app_context():
            user = User(email=self.email, provider="password")
            user.set_password("x")
            db.session.add(user)
            db.session.commit()
            old_id = user.id
        self.assertNotEqual(self.user_id(self.login()), old_id)

    def google(self, **claims):
        claims = {"email": self.email, "email_verified": True, **claims}
        with mock.patch.object(web_login.id_token, "verify_oauth2_token", return_value=claims) as verify:
            r = self.http.post("/api/ask/google", json={"credential": "x"})
        self.assertEqual(verify.call_args[0][2], web_login.GOOGLE_CLIENT_ID)
        return r

    def test_google_login_is_the_same_account_as_the_code_and_the_app(self):
        r = self.google(email=self.email.title())
        headers = {"X-Ask-Token": r.get_json()["token"]}
        self.assertEqual((r.status_code, self.status(headers)), (200, (True, 0)))
        self.assertEqual(self.user_id(headers), self.user_id(self.login()))
        self.add_pack(headers)
        with mock.patch("routes.routes_auth.firebase_auth.verify_id_token", return_value={
                "uid": uuid.uuid4().hex, "email": self.email, "email_verified": True}):
            fb = {"Authorization": "Bearer firebase"}
            self.assertEqual(self.http.post("/api/auth/register", headers=fb, json={}).status_code, 200)
            # The first sign-in of a new app install, with the website's questions waiting in it.
        with app.app_context():
            user = User.query.filter_by(email=self.email).one()
            self.assertEqual((user.id, user.provider), (self.user_id(headers), "firebase"))
            jwt = {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}
        self.assertEqual(self.status(jwt), (True, 5))

    def test_google_login_refused(self):
        self.assertEqual(self.google(email_verified=False).status_code, 400)
        self.assertEqual(self.google(email=None).status_code, 400)
        with mock.patch.object(web_login.id_token, "verify_oauth2_token", side_effect=ValueError):
            self.assertEqual(self.http.post("/api/ask/google", json={"credential": "x"}).status_code, 400)
        self.assertEqual(self.http.post("/api/ask/google", json={}).status_code, 400)

    # --- the streak
    def app_user(self):
        with app.app_context():
            user = User(email=self.email, provider="firebase", firebase_uid=uuid.uuid4().hex)
            db.session.add(user)
            db.session.commit()
            self.uid = user.id
            return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}

    def days(self, *offsets, share=(-3, -1, 4, 5)):
        """The user opens the horoscope on these days (0 = today) and shares on those also in `share`."""
        today = datetime.utcnow().date()
        with app.app_context():
            for n in offsets:
                streak.mark(self.uid, today + timedelta(days=n), shared=n in share)
            out = streak.status(self.uid, today)
            return out["days"], out["reward"]

    def expire(self):
        with app.app_context():
            db.session.get(AskStreak, self.uid).reward_until = datetime.utcnow() - timedelta(minutes=1)
            db.session.commit()

    def test_streak_api(self):
        headers = self.app_user()
        first = self.http.get("/api/ask/status", headers=headers).get_json()["streak"]
        self.assertEqual(first, {"days": 0, "goal": 7, "done_today": False, "shares": 0, "share_goal": 2,
                                 "shared_today": False, "reward": 0})
        for _ in range(2):  # the same day counts once
            r = self.http.post("/api/ask/streak", headers=headers, json={"day": "2020-01-01"}).get_json()
            self.assertEqual((r["streak"]["days"], r["streak"]["done_today"], r["streak"]["shares"]), (1, True, 0))
        for _ in range(2):  # two shares on one day count once
            r = self.http.post("/api/ask/streak", headers=headers, json={"shared": True}).get_json()
            self.assertEqual((r["streak"]["shares"], r["streak"]["shared_today"]), (1, True))
        web = self.login("w" + self.email)
        self.assertEqual(self.http.post("/api/ask/streak", headers=web, json={}).get_json()["streak"]["days"], 0)

    def test_seven_days_give_one_question_that_may_ask_the_future(self):
        headers = self.app_user()
        self.assertEqual(self.days(*range(-6, 0)), (6, 0))
        self.assertEqual(self.days(0), (7, 1))
        self.assertEqual(self.status(headers), (True, 1))
        self.answers(RuntimeError("down"), FUTURE)
        self.assertEqual(self.ask_and_wait(headers)["status"], "failed")
        self.assertEqual(self.status(headers), (True, 1))  # a failed answer costs nothing
        self.add_pack(headers)
        out = self.ask_and_wait(headers)
        self.assertEqual((out["source"], out["remaining"], out["free_available"]), ("reward", 5, True))
        self.assertEqual([self.ask_and_wait(headers)["source"] for _ in range(2)], ["open", "pack"])

    def test_a_missed_day_starts_again(self):
        self.app_user()
        self.assertEqual(self.days(-7, -6, -5, -4, -3, -1), (1, 0))
        self.assertEqual(self.days(0), (2, 0))

    def test_never_more_than_one_earned_question(self):
        self.app_user()
        self.assertEqual(self.days(*range(-13, 1), share=(-10, -9, -3, -1)), (7, 1))
        with app.app_context():
            self.assertTrue(streak.use_reward(self.uid))
            db.session.commit()
            self.assertFalse(streak.use_reward(self.uid))
        self.assertEqual(self.days(0), (7, 0))  # the same day does not earn again
        self.assertEqual(self.days(*range(1, 8))[1], 1)  # the next 7 days do

    def test_the_streak_waits_for_the_second_share(self):
        self.app_user()
        self.assertEqual(self.days(*range(-7, 0), share=(-5,)), (7, 0))
        self.assertEqual(self.days(0, share=()), (7, 0))  # day 8 does not start again
        self.assertEqual(self.days(0, share=(0,)), (7, 1))
        self.assertEqual(self.days(0, share=(0,)), (7, 1))

    def test_a_new_streak_needs_new_shares(self):
        self.app_user()
        self.assertEqual(self.days(*range(-7, 0)), (0, 1))
        self.days(0, share=())
        with app.app_context():
            self.assertEqual(db.session.get(AskStreak, self.uid).shares, 0)

    # --- the app: did it match?
    def verdict(self, headers, matched):
        r = self.http.post("/api/ask/verdict", headers=headers, json={"matched": matched})
        self.assertEqual(r.status_code, 200, r.data)
        return r.get_json()["free_retry"]

    def test_no_match_opens_one_more_try_for_corrected_details(self):
        headers, other = self.app_user(), {**BIRTH, "tob": "11:10"}
        self.answers(GOOD)
        self.assertFalse(self.verdict(headers, False))  # nothing answered yet
        self.assertEqual(self.ask(headers, retry=True).status_code, 402)
        self.ask_and_wait(headers)
        self.assertEqual(self.ask(headers, birth=other, retry=True).status_code, 402)  # not asked for without a "no"
        self.assertTrue(self.verdict(headers, False))
        self.assertTrue(self.verdict(headers, True))  # the first word counts
        r = self.ask(headers, retry=True)
        self.assertEqual((r.status_code, r.get_json()["error"]), (409, "same_birth"))
        self.assertEqual(self.ask(headers, birth=other).status_code, 402)
        self.add_pack(headers)
        out = self.ask_and_wait(headers, birth=other, retry=True)
        self.assertEqual((out["source"], out["retry"], out["remaining"], out["free_retry"]), ("free", True, 5, False))
        self.assertNotIn("[future]", self.ai_calls[-1])
        self.assertFalse(self.verdict(headers, False))
        self.assertEqual(self.ask(headers, birth={**BIRTH, "tob": "12:10"}, retry=True).status_code, 402)

    def test_a_failed_second_try_is_not_used_up(self):
        headers = self.app_user()
        self.answers(GOOD, RuntimeError("down"), GOOD)
        self.ask_and_wait(headers)
        self.verdict(headers, False)
        other = {**BIRTH, "tob": "11:10"}
        self.assertEqual(self.ask_and_wait(headers, birth=other, retry=True)["status"], "failed")
        self.assertEqual(self.ask_and_wait(headers, birth=other, retry=True)["status"], "done")

    def test_a_match_or_the_website_has_no_second_try(self):
        headers = self.app_user()
        self.answers(GOOD)
        self.ask_and_wait(headers)
        self.assertFalse(self.verdict(headers, True))
        web = self.login("w" + self.email)
        self.ask_and_wait(web)
        self.assertEqual(self.http.post("/api/ask/verdict", headers=web, json={"matched": False}).status_code, 400)
        self.assertEqual(self.ask(web, birth={**BIRTH, "tob": "11:10"}, retry=True).status_code, 402)

    def test_app_answers_are_short_and_the_website_stays(self):
        headers, web = self.app_user(), self.login("w" + self.email)
        self.answers(GOOD)
        for who in (headers, web):
            self.ask_and_wait(who)
            self.add_pack(who, 1)
            self.ask_and_wait(who)
        free, paid, web_free, web_paid = self.ai_calls
        self.assertIn("15 to 25 words", free)
        self.assertIn("45 to 75 words", paid)
        self.assertIn("25 to 45 words", web_free)
        self.assertIn("60 to 110 words", web_paid)

    def test_an_unused_question_ends(self):
        headers = self.app_user()
        self.days(*range(-6, 1))
        self.expire()
        self.assertEqual(self.status(headers), (True, 0))

    def test_account_deletion_removes_the_streak(self):
        from modules.auth.account_deletion_service import delete_account_data, resolve_firebase_identity
        self.app_user()
        self.days(0)
        with app.app_context():
            self.assertTrue(delete_account_data(resolve_firebase_identity(db.session.get(User, self.uid).firebase_uid)).user_deleted)
            self.assertIsNone(db.session.get(AskStreak, self.uid))

    def test_account_deletion_keeps_only_that_the_free_answer_was_used(self):
        from modules.auth.account_deletion_service import delete_account_data, resolve_firebase_identity
        headers = self.app_user()
        self.answers(GOOD)
        self.ask_and_wait(headers)
        with app.app_context():
            row = lambda: AskFreeUse.query.filter_by(person_key=free_once.email_key(self.email)).one()
            self.assertIsNotNone(row().birth_key)
            delete_account_data(resolve_firebase_identity(db.session.get(User, self.uid).firebase_uid))
            db.session.expire_all()
            self.assertIsNone(row().birth_key)

    def test_two_streaks_running_and_the_phone_date(self):
        self.app_user()
        threads = [threading.Thread(target=self.days, args=(0,)) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(self.days(), (1, 0))
        now = datetime.utcnow()
        self.assertEqual(streak.user_day(now.date().isoformat()), now.date())
        for bad in ("2020-01-01", "2999-01-01", None, 5):
            self.assertEqual(streak.user_day(bad), (now + streak.IST_OFFSET).date())

    # --- the free question
    def test_free_answer_once(self):
        headers = self.login()
        self.assertEqual(self.status(headers), (True, 0))
        self.answers(GOOD)
        out = self.ask_and_wait(headers)
        self.assertEqual((out["status"], out["source"], out["free_available"]), ("done", "free", False))
        self.assertIn("se kaam ruka", out["answer"])
        self.assertIn("if the chart alone can tell", self.ai_calls[0])
        self.assertNotIn("[future]", self.ai_calls[0])
        self.assertEqual(self.ask(headers).status_code, 402)

    def test_gmail_variants_are_one_person(self):
        self.answers(GOOD)
        self.ask_and_wait(self.login())
        name = self.email.split("@")[0].replace(".", "")
        self.assertEqual(self.status(self.login(f"{name}+2@googlemail.com"))[0], False)

    def test_future_time_gets_a_second_try_then_fails_free_of_charge(self):
        headers = self.login()
        self.answers(FUTURE, GOOD)
        self.assertEqual(self.ask_and_wait(headers)["status"], "done")
        self.assertEqual(len(self.ai_calls), 2)
        other = self.login("x" + self.email)
        self.ai_calls.clear()
        self.answers(FUTURE)
        self.assertEqual(self.ask_and_wait(other)["status"], "failed")
        self.assertEqual(self.status(other), (True, 0))

    def test_ai_error_costs_nothing_and_the_same_id_can_retry(self):
        headers, request_id = self.login(), uuid.uuid4().hex
        self.answers(RuntimeError("down"), GOOD)
        self.ask(headers, request_id)
        self.assertEqual(self.wait(headers, request_id)["status"], "failed")
        self.assertEqual(self.status(headers), (True, 0))
        self.assertEqual(self.ask(headers, request_id).status_code, 202)
        self.assertEqual(self.wait(headers, request_id)["status"], "done")
        self.assertEqual(self.ask(headers, request_id).get_json()["status"], "done")  # replay, not a new question
        self.assertEqual(len(self.ai_calls), 2)

    def test_two_at_once(self):
        headers = self.login()
        self.answers(GOOD, wait=0.6)
        request_id = uuid.uuid4().hex
        self.assertEqual(self.ask(headers, request_id).status_code, 202)
        self.assertEqual(self.ask(headers).status_code, 409)
        self.assertEqual(self.wait(headers, request_id)["status"], "done")

    def test_free_question_race_gives_one(self):
        user_id, wins = self.user_id(self.login()), []

        def claim():
            with app.app_context():
                try:
                    free_once.claim(user_id, "web")
                    wins.append(1)
                except ValueError:
                    pass
        threads = [threading.Thread(target=claim) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len(wins), 1)

    def test_daily_limit_of_free_answers(self):
        headers = self.login()
        with mock.patch.dict(os.environ, {"ASK_FREE_DAILY_LIMIT": "0"}), mock.patch.object(service, "free_daily_limit", lambda: 0):
            r = self.ask(headers)
            self.assertEqual((r.status_code, r.get_json()["error"]), (429, "free_limit_today"))
            self.add_pack(headers)
            self.answers(GOOD)
            self.assertEqual(self.ask_and_wait(headers)["source"], "pack")  # buyers are never stopped

    def test_bad_input(self):
        headers = self.login()
        for over in ({"birth": {}}, {"birth": {**BIRTH, "dob": "2999-01-01"}}, {"birth": {**BIRTH, "lat": 0, "lng": 0}},
                     {"birth": {**BIRTH, "lat": 99}}, {"question": "?"}, {"request_id": "x"}):
            self.assertEqual(self.ask(headers, **over).status_code, 400, over)

    # --- the pack
    def test_pack_answers_may_speak_of_the_future(self):
        headers = self.login()
        self.add_pack(headers, 2)
        self.answers(FUTURE)
        out = self.ask_and_wait(headers)
        self.assertEqual((out["status"], out["source"], out["remaining"], out["free_available"]), ("done", "pack", 1, True))
        self.assertIn("[future]", self.ai_calls[0])
        self.assertEqual(self.ask_and_wait(headers)["remaining"], 0)

    def test_a_fixed_free_question_is_free_also_with_a_pack(self):
        headers = self.login()
        self.add_pack(headers, 2)
        self.answers(GOOD)
        question = "What's on my mind right now?"
        self.assertIn(question, service.FIXED_QUESTIONS)
        out = self.ask_and_wait(headers, question=question)
        self.assertEqual((out["source"], out["remaining"], out["free_available"]), ("free", 2, False))
        self.assertEqual(self.ask_and_wait(headers, question=question)["remaining"], 1)  # the free one is used

    def test_app_challenge_is_only_for_newcomers(self):
        """After that a free question is an own one about anything, and goes before the pack."""
        headers = self.app_user()
        get = lambda: self.http.get("/api/ask/status", headers=headers).get_json()
        self.assertTrue(get()["intro"])
        self.add_pack(headers, 2)
        self.assertFalse(get()["intro"])
        self.answers(FUTURE)
        out = self.ask_and_wait(headers)
        self.assertEqual((out["status"], out["source"], out["remaining"], out["free_available"]), ("done", "open", 2, False))
        self.assertIn("[future]", self.ai_calls[0])
        self.assertFalse(self.verdict(headers, False))  # no "did it match" after it, so no second try
        self.assertEqual(self.ask_and_wait(headers)["remaining"], 1)

    def test_app_newcomer_gets_the_past_only(self):
        headers = self.app_user()
        self.answers(GOOD)
        out = self.ask_and_wait(headers)
        self.assertEqual((out["source"], out["free_available"], out["intro"]), ("free", False, False))
        self.assertNotIn("[future]", self.ai_calls[0])

    def test_roman_question_gets_a_roman_answer(self):
        headers = self.login()
        self.add_pack(headers, 3)
        self.answers(ai("काम रुका हुआ है।"), ai("Kaam ruka hua hai."))
        self.assertIn("Kaam ruka", self.ask_and_wait(headers)["answer"])
        # Twice in the wrong letters, or no second answer: still an answer.
        self.ai_calls.clear()
        self.answers(ai("काम रुका हुआ है।"), RuntimeError("down"))
        self.assertIn("काम रुका", self.ask_and_wait(headers)["answer"])

    def test_pack_failure_costs_nothing(self):
        headers = self.login()
        self.add_pack(headers)
        self.answers(RuntimeError("down"))
        self.assertEqual(self.ask_and_wait(headers)["status"], "failed")
        self.assertEqual(self.status(headers), (True, 5))

    def order(self, headers):
        order_id = "order_" + uuid.uuid4().hex[:14]
        with mock.patch.object(chat_pack_service, "razorpay_client") as client:
            client.order.create.return_value = {"id": order_id}
            out = self.http.post("/api/ask/pack/order", headers=headers).get_json()
            self.assertEqual(client.order.create.call_args[0][0]["amount"], 9900)
        self.assertEqual((out["order_id"], out["amount"], out["questions"]), (order_id, 9900, 5))
        return order_id

    def test_payment(self):
        from modules.payments.payment_models import PaymentStatus
        headers = self.login()
        body = {"order_id": self.order(headers), "payment_id": "pay_" + uuid.uuid4().hex[:14], "razorpay_signature": "s"}
        with mock.patch("modules.payments.razorpay_provider.RazorpayProvider.verify") as verify:
            verify.return_value = SimpleNamespace(status=PaymentStatus.VERIFICATION_FAILED if hasattr(
                PaymentStatus, "VERIFICATION_FAILED") else None, message="bad")
            self.assertEqual(self.http.post("/api/ask/pack/verify", headers=headers, json=body).status_code, 400)
            self.assertEqual(self.status(headers)[1], 0)
            stranger = self.login("s" + self.email)
            verify.return_value = SimpleNamespace(status=PaymentStatus.VERIFIED, message="")
            self.assertEqual(self.http.post("/api/ask/pack/verify", headers=stranger, json=body).status_code, 400)
            for _ in range(2):
                self.assertEqual(self.http.post("/api/ask/pack/verify", headers=headers, json=body).get_json()["remaining"], 5)

    def test_payment_reaches_the_buyer_who_closed_the_page(self):
        headers = self.login()
        order_id = self.order(headers)

        def captured(amount):
            event = {"event": "payment.captured", "payload": {"payment": {"entity": {
                "id": "pay_" + uuid.uuid4().hex[:14], "order_id": order_id, "amount": amount}}}}
            with mock.patch("modules.payments.razorpay_provider.RazorpayProvider.verify_webhook_signature", return_value=True):
                return self.http.post("/webhook", json=event).status_code
        self.assertEqual((captured(100), self.status(headers)[1]), (200, 0))
        self.assertEqual((captured(9900), self.status(headers)[1]), (200, 5))
        self.assertEqual((captured(9900), self.status(headers)[1]), (200, 5))

    # --- old app versions after the switch
    def test_one_free_switch_for_the_old_route(self):
        headers = self.login()
        user_id = self.user_id(headers)
        with app.app_context():
            jwt = {"Authorization": f"Bearer {create_access_token(identity=str(user_id))}"}
        seen = []

        def engine(birth, question, **kw):
            seen.append(kw)
            return {"answer": "x", "concern_category": None}
        with mock.patch.dict(os.environ, {"ASKNOW_ONE_FREE": "true"}), mock.patch("routes.routes_chat.chat_engine", engine):
            body = {"birth": BIRTH, "question": QUESTION}
            self.assertEqual(self.http.post("/api/chat/free", headers=jwt, json=body).status_code, 200)
            self.assertEqual(self.http.post("/api/chat/free", headers=jwt, json=body).status_code, 403)
            self.assertFalse(self.http.get("/api/chat/status", headers=jwt).get_json()["free_available"])
        self.assertEqual(seen, [{"past_only": True}])
        self.assertTrue(self.http.get("/api/chat/status", headers=jwt).get_json()["free_available"])  # switch off: daily


class PastFactsTests(unittest.TestCase):
    def test_no_future_period_in_the_facts(self):
        text = asknow_desk.build_now_prompt(PAST_FACTS, QUESTION, ["Other"])
        self.assertNotIn("[future]", text)
        self.assertGreater(len([s for s in PAST_FACTS["transits"]["stays"] if s["state"] == "past"]), 8)
        self.assertIn("[future]", asknow_desk.build_app_prompt(FULL_FACTS, QUESTION, ["Other"]))

    def test_points_become_a_numbered_list(self):
        question = "मुझे अभी क्या परेशानी आ रही है?"
        facts = asknow_desk.facts_for(BIRTH, question, past_only=True)
        self.assertEqual(facts["topic"], "present")
        now = next(a for a in facts["dasha"]["antardashas"] if a["state"] == "current")["id"]
        rows = [{"area": "काम", "what": f"{{{now}.start}} से काम अटक रहा है।"}, {"area": "मन:", "what": "नींद टूटती है।"}]
        text = asknow_desk.result(ai("काम सबसे बड़ी परेशानी है।", points=rows), facts, ["Other"], True)["answer"]
        self.assertRegex(text, r"है।\n\n1\. काम: \d\d-\d\d-\d{4} से काम अटक रहा है।\n\n2\. मन: नींद टूटती है।\n\nThis answer")
        with self.assertRaises(ValueError):
            asknow_desk.result(ai("ठीक", points=[{"area": "काम", "what": f"{{{now}.end}} तक"}]), facts, ["Other"], True)

    def test_same_day_is_written_once(self):
        facts = asknow_desk.facts_for(BIRTH, "मुझे अभी क्या परेशानी आ रही है?", True)
        day = next(r["id"] for r in facts["dasha"]["antardashas"] if r["state"] == "current") + ".start"
        for joiner in (" और ", ", ", " and "):
            text = asknow_desk.result(ai(f"बदलाव {{{day}}}{joiner}{{{day}}} को हुआ।"), facts, ["Other"], True)["answer"]
            self.assertRegex(text, r"^बदलाव \d\d-\d\d-\d{4} को हुआ।")

    def test_each_fixed_question_has_its_own_opening(self):
        pairs = (("मुझे अभी क्या परेशानी आ रही है?", "What's troubling me right now?"),
                 ("मेरे पिछले 2 महीने कैसे गए?", "How have my last 2 months been?"),
                 ("मेरी ज़िंदगी का सबसे मुश्किल समय कब था?", "When was the hardest time of my life?"),
                 ("मेरे मन में अभी क्या चल रहा है?", "What's on my mind right now?"))
        rules = [{asknow_desk._opening(q) for q in pair} for pair in pairs]
        self.assertEqual([len(r) for r in rules], [1, 1, 1, 1])
        self.assertEqual(len(set.union(*rules)), 4)

    def test_the_free_questions_name_no_matter(self):
        # The same texts as FREE_QUESTIONS on the website and in the app.
        for q in ("मुझे अभी क्या परेशानी आ रही है?", "मेरे पिछले 2 महीने कैसे गए?", "मेरी ज़िंदगी का सबसे मुश्किल समय कब था?",
                  "मेरे मन में अभी क्या चल रहा है?", "What's troubling me right now?",
                  "How have my last 2 months been?", "When was the hardest time of my life?", "What's on my mind right now?"):
            self.assertEqual(asknow_desk.detect_topic(q), "general", q)

    def test_facts_of_other_tools_are_unchanged(self):
        self.assertTrue(all(s["end"] >= "2020" for s in FULL_FACTS["transits"]["stays"]))
        self.assertLess(len(FULL_FACTS["transits"]["stays"]), 40)


class FunnelTests(unittest.TestCase):
    KEY = {"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]}
    DAY = "2031-03-04"  # a day no other test writes to

    def setUp(self):
        rate_limit.reset_memory_for_tests()
        rate_limit._redis_checked, rate_limit._redis_client = True, None
        self.http = app.test_client()
        self.clear()
        self.addCleanup(self.clear)

    def clear(self):
        with app.app_context():
            AskVisitStep.query.filter(AskVisitStep.created_at > datetime(2031, 1, 1)).delete()
            ChatPack.query.filter(ChatPack.created_at > datetime(2031, 1, 1)).delete()
            Order.query.filter(Order.created_at > datetime(2031, 1, 1)).delete()
            db.session.commit()

    def send(self, visit, step, at="10:00", **over):
        clock = mock.Mock(wraps=datetime)
        clock.utcnow.return_value = datetime.fromisoformat(f"{self.DAY}T{at}:00") - funnel.IST
        with mock.patch.object(funnel, "datetime", clock):
            return self.http.post("/api/ask/track", json={"visit": visit, "step": step, **over}).status_code

    def numbers(self):
        r = self.http.get(f"/admin/api/ask-challenge?from={self.DAY}&to={self.DAY}", headers=self.KEY)
        self.assertEqual(r.status_code, 200, r.data)
        return r.get_json()

    def test_a_step_counts_once_per_visit(self):
        for step, at in (("view", "00:05"), ("view", "00:06"), ("submit", "00:07"), ("answer", "00:09"), ("yes", "00:10")):
            self.assertEqual(self.send("visit-one-1", step, at, detail="q2", source="Instagram", language="hi"), 204)
        self.send("visit-two-2", "view", "23:55", source="", language="en")
        self.send("visit-two-2", "failed", "23:56", detail="busy", language="en")
        out = self.numbers()
        self.assertEqual((out["total"]["view"], out["total"]["yes"], out["total"]["no"]), (2, 1, 0))
        self.assertEqual(out["by_question"]["q2"]["yes"], 1)
        self.assertNotIn("busy", out["by_question"])
        self.assertEqual((out["by_source"]["instagram"]["view"], out["by_source"]["direct"]["view"]), (1, 1))
        self.assertEqual(out["by_language"]["en"]["view"], 1)
        self.assertEqual(out["app"]["answers"], 0)
        self.assertEqual(list(out["by_day"]), [self.DAY])  # days are Indian days
        self.assertEqual(out["failures"], {"busy": 1})
        self.assertEqual([v["source"] for v in out["visits"]], ["direct", "instagram"])
        self.assertEqual([(s["step"], s["after"]) for s in out["visits"][1]["steps"]],
                         [("view", 0), ("submit", 120), ("answer", 240), ("yes", 300)])

    def test_bad_steps_and_guard(self):
        for visit, step in (("short", "view"), ("visit-one-1", "bad"), (None, "view"), ("a b c d e f g", "view")):
            self.assertEqual(self.send(visit, step), 400)
        self.assertEqual(self.send("visit-one-1", "view", detail="Ravi <x>", source="a b<c>"), 204)
        self.assertEqual(self.numbers()["by_source"]["abc"]["view"], 1)
        self.assertIn(self.http.get("/admin/api/ask-challenge").status_code, (401, 403))
        self.assertEqual(self.http.get("/admin/api/ask-challenge?from=x", headers=self.KEY).status_code, 400)

    def test_money_counts_paid_only_and_not_the_owner(self):
        when = datetime(2031, 3, 4, 6)
        with app.app_context():
            for order_id, state, amount in (("order_a", "success", 99), ("order_b", "pending", 99), ("GP_x", "success", 99), ("order_c", "success", 51)):
                db.session.add(ChatPack(user_id=0, amount=amount, questions_total=5, status=state, razorpay_order_id=order_id, created_at=when))
            for email, state in (("buyer@example.com", "PAID"), ("late@example.com", "CREATED"), ("Owner@example.com", "PAID")):
                db.session.add(Order(name="x", email=email, product="consultation_birth_time", status=state, payment_status=state, created_at=when))
            db.session.commit()
        with mock.patch.dict(os.environ, {"INTERNAL_TEST_EMAILS": "owner@example.com"}):
            self.assertEqual(self.numbers()["money"], {"packs_paid": 1, "bookings_started": 2, "bookings_paid": 1})


class BirthFormatTest(unittest.TestCase):
    def test_old_profile_formats(self):
        from routes.routes_ask import _birth
        place = {"lat": 26.85, "lng": 80.95}
        want = {"dob": "1990-05-04", "tob": "22:30", **place}
        for dob, tob in [("1990-05-04", "22:30"), ("04-05-1990", "10:30 PM"), ("1990-05-04", "22:30:00")]:
            self.assertEqual(_birth({"dob": dob, "tob": tob, **place}), want)
        self.assertEqual(_birth({"dob": "1990-05-04", "tob": "9:05", **place})["tob"], "09:05")
        for dob, tob in [("", "10:00"), ("1990-05-04", ""), ("1990-13-04", "10:00"), ("1990-05-04", "99:99")]:
            self.assertIsNone(_birth({"dob": dob, "tob": tob, **place}))


if __name__ == "__main__":
    unittest.main()
