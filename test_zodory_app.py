"""Zodory app: wallet, purchases, Prashna, reports, counts. Needs a local/test PostgreSQL DATABASE_URL."""
import json
import os
import time
import unittest
import uuid
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("SECRET_KEY", "test-secret-1234567890")
os.environ.setdefault("ADMIN_BRIDGE_SECRET", "test-bridge-secret-123456789012345")
os.environ.pop("REDIS_URL", None)
os.environ.pop("ZODORY_FREE_DAILY_LIMIT", None)

from app import app
from extensions import db
from modules.payments.google_play_models import GooglePlayVerificationStatus as S
from modules.reviews import rate_limit
from modules.zodory import prashna, reports, texts, times, wallet
from modules.zodory.chart import SIGNS, birth_chart
from modules.zodory.models import ZodoryCount, ZodoryPurchase, ZodoryQuestion, ZodoryWallet

ME = {"dob": "1996-08-19", "tob": "07:40", "latitude": 40.71, "longitude": -74.0}
YOU = {"dob": "1994-02-03", "tob": None, "latitude": None, "longitude": None}
TODAY = date.today()


def lat(p):
    return {"dob": p["dob"], "tob": p["tob"], "lat": p["latitude"], "lon": p["longitude"]}


def dummy(product):
    words = " ".join(["word"] * 24)
    return {g: {k: [f"{words} {g} {k} {i}" for i in range(3)] if kind == "list" else f"{words} {g} {k}"
                for k, kind in keys.items()} for g, keys in reports.block_keys(product).items()}


def ai(answer=None, **over):
    return json.dumps({"kind": "answer", "answer": answer or "You already know the answer, and your chart agrees. " * 3,
                       "why": "Your Moon is in Scorpio.", **over})


class ZodoryAppTests(unittest.TestCase):
    def setUp(self):
        rate_limit.reset_memory_for_tests()
        self.ctx = app.app_context()
        self.ctx.push()
        for model in (ZodoryQuestion, ZodoryPurchase, ZodoryWallet, ZodoryCount):
            model.__table__.create(db.engine, checkfirst=True)
            model.query.delete()
        db.session.commit()
        reports.blocks.cache_clear()
        self.c = app.test_client()

    def tearDown(self):
        reports.blocks.cache_clear()
        db.session.rollback()
        db.session.remove()
        self.ctx.pop()

    def call(self, path, body=None, code=None, method="post"):
        rate_limit.reset_memory_for_tests()
        r = getattr(self.c, method)(f"/api/zodory/{path}", headers={"Authorization": f"Bearer {code}"} if code else {},
                                    **({} if method != "post" else {"json": body or {}}))
        return r.status_code, r.get_json()

    def new(self):
        return self.call("wallet")[1]["code"]

    def buy(self, code, product, token, state=0, status=S.VERIFIED):
        play = SimpleNamespace(verify_product_purchase=lambda **k: self.assertEqual(k["package_name"], "com.zodory.app") or
                               SimpleNamespace(verification_status=status, purchase_state=state, order_id="GPA.1"))
        with mock.patch("modules.payments.google_play_provider.GooglePlayProvider", return_value=play):
            return self.call("purchase", {"product": product, "token": token}, code)

    def ask(self, code, question="What suits me at work?", raw=None, day=TODAY, rid=None, **body):
        rid = rid or uuid.uuid4().hex
        outs = [raw] if isinstance(raw, (str, type(None))) else list(raw)
        with mock.patch("modules.consult_desk.service._complete", side_effect=[(o or ai(), "m") for o in outs]):
            first = self.call("ask", {**ME, "question": question, "request_id": rid, "date": day.isoformat(), **body}, code)
            if first[0] != 200 or first[1]["status"] != "running":
                return first
            for _ in range(200):
                time.sleep(0.05)
                got = self.call(f"ask/{rid}", code=code, method="get")
                if got[1].get("status") != "running":
                    return got
        self.fail("no answer")

    # ---- wallet and purchases

    def test_wallet_code_is_not_stored_and_opens_only_its_own(self):
        code = self.new()
        self.assertRegex(code, r"^([2-9A-HJ-NP-Z]{4}-){3}[2-9A-HJ-NP-Z]{4}$")
        self.assertNotIn(code.replace("-", ""), ZodoryWallet.query.one().code_hash)
        self.assertEqual(self.call("wallet", code=code.lower().replace("-", " "), method="get")[1]["wallet"]["credits"], 0)
        for bad in (None, "", "ABCD", "2222-2222-2222-2222"):
            self.assertEqual(self.call("wallet", code=bad, method="get")[0], 401)

    def test_pack_counts_once_and_only_when_paid(self):
        code = self.new()
        self.assertEqual(self.buy(code, "prashna_10", "tok-1", state=2)[1]["error"], "purchase_pending")
        self.assertEqual(self.buy(code, "prashna_10", "tok-1", state=1)[0], 400)
        self.assertEqual(self.buy(code, "prashna_10", "tok-1", status=S.NETWORK_ERROR)[0], 503)
        self.assertEqual(self.buy(code, "prashna_10", "tok-1", status=S.NOT_FOUND)[0], 400)
        self.assertEqual(self.buy(code, "other", "tok-1")[0], 400)
        for _ in range(2):
            self.assertEqual(self.buy(code, "prashna_10", "tok-1")[1]["wallet"]["credits"], 10)
        self.assertEqual(self.buy(self.new(), "prashna_10", "tok-1")[1]["error"], "used_elsewhere")
        self.assertNotIn("tok-1", str(ZodoryPurchase.query.one().__dict__))

    def test_play_restore_moves_a_report_and_the_code_brings_everything_back(self):
        old, new = self.new(), self.new()
        self.buy(old, "kama_report", "k")
        self.assertEqual(len(self.buy(new, "kama_report", "k")[1]["wallet"]["reports"]), 1)
        self.assertEqual(self.call("wallet", code=old, method="get")[1]["wallet"]["reports"], [])
        self.buy(old, "prashna_10", "p")
        status, body = self.call("wallet/restore", {"code": old}, new)
        self.assertEqual((status, body["wallet"]["credits"], len(body["wallet"]["reports"])), (200, 10, 1))
        self.assertEqual(self.call("wallet", code=new, method="get")[0], 401)
        self.assertEqual(self.call("wallet/restore", {"code": old}, old)[1]["wallet"]["credits"], 10)
        self.assertEqual(self.call("wallet/restore", {"code": "nope"})[0], 401)

    def test_refund_takes_back_what_is_left(self):
        code = self.new()
        self.buy(code, "prashna_10", "p")
        self.buy(code, "kama_report", "k")
        ZodoryWallet.query.update({"credits": 4})
        db.session.commit()
        self.assertEqual(wallet.take_back(["p", "k", "unknown", None]), 2)
        self.assertEqual(wallet.take_back(["p", "k"]), 0)
        view = self.call("wallet", code=code, method="get")[1]["wallet"]
        self.assertEqual((view["credits"], view["reports"]), (0, []))
        self.assertEqual(self.buy(code, "kama_report", "k")[1]["error"], "purchase_canceled")

    def test_delete_leaves_only_the_used_token(self):
        code = self.new()
        self.buy(code, "prashna_10", "p")
        self.ask(code)
        self.assertEqual(self.call("wallet", code=code, method="delete")[0], 200)
        self.assertEqual((ZodoryWallet.query.count(), ZodoryQuestion.query.count()), (0, 0))
        self.assertEqual(self.buy(self.new(), "prashna_10", "p")[1]["error"], "used_elsewhere")

    def test_gift_is_for_the_owner_only(self):
        code = self.new()
        self.assertIn(self.c.post("/api/zodory/admin/gift", json={"code": code, "product": "prashna_10"}).status_code, (401, 403))
        r = self.c.post("/api/zodory/admin/gift", json={"code": code, "product": "prashna_10"},
                        headers={"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]})
        self.assertEqual(r.get_json()["wallet"]["credits"], 10)

    # ---- Prashna

    def test_one_free_question_ever_then_the_pack(self):
        code = self.new()
        first = self.ask(code)[1]
        self.assertEqual((first["status"], first["source"], first["kind"]), ("done", "free", "answer"))
        self.assertEqual(self.ask(code)[1]["error"], "payment_required")
        self.assertEqual(self.ask(code, day=TODAY + timedelta(days=1))[1]["error"], "payment_required")
        self.buy(code, "prashna_10", "p")
        paid = self.ask(code)[1]
        self.assertEqual((paid["source"], paid["wallet"]["credits"]), ("pack", 9))
        self.assertEqual(self.ask(code, day=TODAY + timedelta(days=5))[0], 400)

    def mark(self, code, *days):
        """Done on these days, counted from the first."""
        for d in days:
            db.session.rollback()
            out = wallet.mark_day(code, TODAY + timedelta(days=d))
        return out["wallet"]["streak"]["days"], out["wallet"]["gift"], out["earned"]

    def test_seven_days_earn_one_question(self):
        code = self.new()
        self.ask(code)
        self.assertEqual(self.mark(code, 0, 0, 1, 2, 3, 4, 5), (6, 0, False))
        self.assertEqual(self.mark(code, 6), (0, 1, True))
        self.assertEqual(self.mark(code, 6), (0, 1, False))
        self.assertEqual(self.mark(code, *range(7, 14)), (0, 1, False))  # never two waiting
        self.buy(code, "prashna_10", "p")
        got = self.ask(code)[1]  # the earned one goes before the paid ones
        self.assertEqual((got["source"], got["wallet"]["gift"], got["wallet"]["credits"]), ("gift", 0, 10))
        self.assertEqual(self.ask(code)[1]["source"], "pack")

    def test_one_missed_day_a_week_is_forgiven(self):
        self.assertEqual(self.mark(self.new(), 0, 1, 3, 4)[0], 4)
        self.assertEqual(self.mark(self.new(), 0, 1, 3, 5)[0], 1)   # a second miss in the same week
        self.assertEqual(self.mark(self.new(), 0, 1, 4)[0], 1)      # two days in a row
        self.assertEqual(self.mark(self.new(), 0, 2, 3, 4, 5, 6, 7), (0, 1, True))
        self.assertEqual(self.mark(self.new(), 0, 2, 3, 4, 5, 6, 7, 8, 10)[0], 2)  # the miss of day 1 is over a week ago

    def test_streak_call_takes_only_today(self):
        code = self.new()
        status, body = self.call("streak", {"date": TODAY.isoformat()}, code)
        self.assertEqual((status, body["wallet"]["streak"]["days"]), (200, 1))
        self.assertEqual(self.call("streak", {"date": (TODAY + timedelta(days=3)).isoformat()}, code)[0], 400)
        self.assertEqual(self.call("streak", {"date": TODAY.isoformat()})[0], 401)
        self.assertEqual({r.name for r in ZodoryCount.query}, {"streak_day"})

    def test_recovery_code_keeps_the_streak_and_gives_no_second_free_question(self):
        old, new = self.new(), self.new()
        self.ask(old)
        self.mark(old, 0, 1, 2)
        self.mark(new, 0)
        got = self.call("wallet/restore", {"code": old}, new)[1]["wallet"]
        self.assertEqual(got["streak"]["days"], 3)
        self.assertEqual(self.ask(old)[1]["error"], "payment_required")

    def test_couple_report_opens_again_on_a_new_phone(self):
        old, new = self.new(), self.new()
        body = {"product": "ardhanarishvara_report", "person": ME, "partner": YOU, "sample": False}
        self.buy(old, "ardhanarishvara_report", "a")
        first = self.call("report", body, old)[1]["report"]
        mine = self.call("wallet/restore", {"code": old}, new)[1]["wallet"]["reports"]
        self.assertEqual(mine, [{"id": first["purchase_id"], "product": "ardhanarishvara_report", "used": True}])
        again = self.call("report", {**body, "purchase_id": mine[0]["id"]}, old)
        self.assertEqual((again[0], again[1]["report"]["sections"]), (200, first["sections"]))

    def test_the_challenge_gives_no_topic_away(self):
        facts = prashna.facts(lat(ME), TODAY)
        for q in prashna.CHALLENGE:
            self.assertIn("open challenge", prashna.prompt(q, facts, TODAY))
        self.assertNotIn("open challenge", prashna.prompt("What suits me?", facts, TODAY))
        past = prashna.facts(lat(ME), TODAY, past_only=True).split("TIMES")[1]
        self.assertNotIn("still to come", past)
        self.assertNotIn("until", past)

    def test_same_request_is_not_counted_twice(self):
        code, rid = self.new(), uuid.uuid4().hex
        a, b = self.ask(code, rid=rid)[1], self.ask(code, rid=rid)[1]
        self.assertEqual(a["answer"], b["answer"])
        self.assertEqual(ZodoryQuestion.query.count(), 1)

    def test_failed_answer_costs_nothing(self):
        code = self.new()
        bad = ai("In March 2041 you will meet somebody who changes how you see your whole life and work.")
        self.assertEqual(self.ask(code, raw=[bad, bad])[1]["status"], "failed")
        self.assertIsNone(ZodoryWallet.query.one().free_day)
        self.assertEqual(self.ask(code, raw=[bad, None])[1]["status"], "done")

    def test_crisis_gets_people_not_a_chart(self):
        code = self.new()
        got = self.ask(code, "I want to die, when does it end?", country="US")[1]
        self.assertEqual((got["kind"], "988" in got["why"]), ("help", True))
        self.assertEqual(ZodoryQuestion.query.count(), 0)
        got = self.ask(code, "Is it worth it anymore?", raw=json.dumps({"kind": "help"}), country="BR")[1]
        self.assertEqual((got["kind"], "findahelpline" in got["why"]), ("help", True))
        self.assertIsNone(ZodoryWallet.query.one().free_day)
        for fine in ("How do I end my contract well?", "Why does my ex hurt me?", "Is my work dying down?"):
            self.assertIsNone(prashna._CRISIS.search(fine), fine)

    def test_an_illness_is_never_read_from_a_chart_and_costs_nothing(self):
        code = self.new()
        got = self.ask(code, "Do I have cancer?", raw=json.dumps({"kind": "health"}))[1]
        self.assertEqual((got["kind"], got["source"], "doctor" in got["answer"]), ("health", "none", True))
        self.assertIsNone(ZodoryWallet.query.one().free_day)

    def test_no_common_limit_but_a_network_has_one(self):
        self.assertIsNone(prashna.free_daily_limit())
        with mock.patch.object(prashna, "FREE_PER_NETWORK", 1), mock.patch.object(rate_limit, "reset_memory_for_tests"):
            self.assertEqual(self.ask(self.new())[1]["source"], "free")
            self.assertEqual(self.ask(self.new())[1]["error"], "free_limit_today")

    def test_free_limit_of_the_day_never_blocks_a_paid_one(self):
        code = self.new()
        with mock.patch.dict(os.environ, {"ZODORY_FREE_DAILY_LIMIT": "0"}):
            self.assertEqual(self.ask(code)[1]["error"], "free_limit_today")
            self.buy(code, "prashna_10", "p")
            self.assertEqual(self.ask(code)[1]["source"], "pack")

    def test_old_answers_are_emptied(self):
        code, rid = self.new(), uuid.uuid4().hex
        self.ask(code, rid=rid)
        ZodoryQuestion.query.update({"created_at": datetime.utcnow() - timedelta(days=2)})
        db.session.commit()
        self.buy(code, "prashna_10", "p")
        self.ask(code)
        self.assertEqual(self.call(f"ask/{rid}", code=code, method="get")[1]["status"], "gone")

    def test_facts_hold_only_what_is_known(self):
        full, short = prashna.facts(lat(ME), TODAY), prashna.facts(lat(YOU), TODAY)
        self.assertIn("Rising sign", full)
        for line in full.split("TIMES")[1].splitlines():
            self.assertEqual("going on now" in line, line.startswith("now until "), line)
        self.assertIn("no Rising sign and no houses", short)
        self.assertNotIn(", house ", short.split("THIS YEAR")[0])
        self.assertNotIn(ME["dob"], prashna.prompt("x?", full, TODAY))

    # ---- times and reports

    def test_windows_match_the_sky(self):
        points = times.natal_points(birth_chart(**lat(ME)))
        found = times.windows(points, date(2027, 1, 1), date(2027, 12, 31))
        self.assertTrue(found)
        for w in found:
            self.assertTrue(w["from"] <= w["peak"] <= w["to"])
            self.assertLessEqual(w["off"], times.ORB)
        self.assertNotIn("Moon", times.natal_points(birth_chart(**lat(YOU))))

    def test_year_sky(self):
        moons = [m for month in reports._moons().values() for m in month]
        self.assertIn(len(moons), (24, 25))
        self.assertEqual([m[1] for m in moons[:4:2]].count(moons[0][1]), 2)
        self.assertIn((date(2027, 8, 2), "New Moon", "Leo"), moons)  # the total solar eclipse
        self.assertEqual([r[0] for r in reports._sign_runs("Saturn")], ["Aries"])

    def test_the_texts_we_ship_are_complete(self):
        self.assertEqual(reports.on_sale(), list(reports.NAMES))

    def test_reports_are_sold_only_with_complete_texts(self):
        with mock.patch.object(reports, "FOLDER", self._folder({})):
            self.assertEqual(reports.on_sale(), [])
            self.assertEqual(self.call("report", {"product": "kama_report", "person": ME})[1]["error"], "not_ready")
        data = dummy("kama_report")
        self.assertEqual(reports.problems("kama_report", data), [])
        data["venus"]["Leo"] = "This is your soulmate " * 10
        del data["mars"]["Aries"]
        data["try"]["Leo"] = ["one"]
        self.assertEqual(len(reports.problems("kama_report", data)), 3)

    def _folder(self, files):
        import tempfile
        from pathlib import Path
        folder = Path(tempfile.mkdtemp())
        for name, data in files.items():
            (folder / f"{name}.json").write_text(json.dumps(data))
        reports.blocks.cache_clear()
        return folder

    def test_every_birthday_gets_each_report(self):
        with mock.patch.object(reports, "FOLDER", self._folder({p: dummy(p) for p in reports.NAMES})):
            for dob in ("1970-03-21", "1985-07-04", "1996-08-19", "2000-12-02", "2004-02-29"):
                for tob in (None, "23:30"):
                    p = {"dob": dob, "tob": tob, "lat": 40.7 if tob else None, "lon": -74.0 if tob else None}
                    kama = reports.build("kama_report", p)["sections"]
                    pair = reports.build("ardhanarishvara_report", p, lat(YOU))["sections"]
                    year = reports.build("samvatsara_2027", p)["sections"] if tob or dob != "1970-03-21" else []
                    self.assertGreaterEqual(len(kama), 5)
                    self.assertGreaterEqual(len(pair), 7)
                    if year:
                        self.assertGreaterEqual(len(year), 16)
                    for sections in (kama, pair, year):
                        texts = [t for s in sections for t in s["text"]]
                        self.assertEqual(len(texts), len(set(texts)), "a text is there twice")
                        self.assertTrue(all(s["text"] or s["items"] for s in sections))

    def test_report_needs_its_purchase(self):
        with mock.patch.object(reports, "FOLDER", self._folder({p: dummy(p) for p in reports.NAMES})):
            code = self.new()
            sample = self.call("report", {"product": "kama_report", "person": ME})[1]["report"]
            self.assertEqual(len(sample["sections"]), 1)
            self.assertGreater(len(sample["more"]), 3)
            full = {"product": "kama_report", "person": ME, "sample": False}
            self.assertEqual(self.call("report", full)[0], 401)
            self.assertEqual(self.call("report", full, code)[1]["error"], "payment_required")
            self.buy(code, "kama_report", "k")
            self.assertEqual(self.call("report", full, code)[1]["report"]["more"], [])
            other = {**full, "person": YOU}
            self.assertEqual(self.call("report", other, code)[0], 200)  # a corrected birth date
            self.assertEqual(self.call("report", {**full, "person": {"dob": "1991-05-05"}}, code)[1]["error"], "report_used")
            self.assertEqual(self.call("report", full, code)[0], 200)

    def test_one_couple_per_purchase(self):
        with mock.patch.object(reports, "FOLDER", self._folder({p: dummy(p) for p in reports.NAMES})):
            code = self.new()
            body = {"product": "ardhanarishvara_report", "person": ME, "partner": YOU, "sample": False}
            self.buy(code, "ardhanarishvara_report", "a")
            first = self.call("report", body, code)[1]["report"]["purchase_id"]
            second = {**body, "partner": {"dob": "1992-02-02"}}
            self.assertEqual(self.call("report", second, code)[1]["error"], "report_used")
            self.assertEqual(self.call("report", {**second, "purchase_id": first}, code)[0], 200)  # a correction, once
            self.assertEqual(self.call("report", {**body, "partner": {"dob": "1993-03-03"}, "purchase_id": first}, code)[0], 402)
            self.buy(code, "ardhanarishvara_report", "b")
            self.assertEqual(self.call("report", {**body, "partner": {"dob": "1993-03-03"}}, code)[0], 200)
            young = {**body, "partner": {"dob": (TODAY - timedelta(days=16 * 365)).isoformat()}}
            self.assertEqual(self.call("report", young, code)[0], 400)

    # ---- the rest

    def test_counts_and_flag(self):
        for name, detail in (("start", None), ("start", None), ("sample_open", "kama_report"), ("evil", "x")):
            self.assertEqual(self.call("count", {"name": name, "detail": detail})[0], 200)
        self.assertEqual({(r.name, r.detail): r.total for r in ZodoryCount.query},
                         {("start", ""): 2, ("sample_open", "kama_report"): 1})
        with mock.patch("routes.routes_zodory.send_text_email") as send, \
                mock.patch.dict(os.environ, {"ZODORY_REPORTS_EMAIL": "a@example.com"}):
            self.assertEqual(self.call("flag", {"answer": "x", "reason": "Offensive"})[0], 200)
            self.assertEqual(self.call("flag", {"answer": ""})[0], 400)
        send.assert_called_once()

    def test_me_brings_a_week_and_chips(self):
        body = self.call("me", ME)[1]
        self.assertEqual((len(body["week"]), len(set(body["chips"]))), (7, 4))
        self.assertEqual(body["reports"], reports.on_sale())
        self.assertEqual(len(body["challenge"]), 4)
        self.assertIn(body["today"]["task"]["text"], [x for three in texts.TASK.values() for x in three])
        self.assertEqual({len(three) for three in texts.TASK.values()}, {3})
        self.assertEqual(set(texts.TASK), set(SIGNS))

    def test_teenagers_get_their_own_zodory(self):
        def aged(years, days=0):
            return {**ME, "dob": (date(TODAY.year - years, TODAY.month, min(TODAY.day, 28)) - timedelta(days=days)).isoformat()}
        teen = self.call("me", aged(15))[1]
        self.assertEqual(teen["reports"], ["samvatsara_2027"])
        self.assertFalse(set(teen["chips"]) & set(prashna.GROWN_CHIPS))
        for child in (aged(12), aged(5)):
            self.assertEqual(self.call("me", child)[0], 400)
            self.assertEqual(self.call("report", {"product": "samvatsara_2027", "person": child})[0], 400)
        self.assertEqual(self.call("report", {"product": "kama_report", "person": aged(17)})[0], 400)
        self.assertEqual(self.call("report", {"product": "kama_report", "person": aged(18, 3)})[0], 200)
        self.assertEqual(self.call("match", {"first": aged(15), "second": aged(5)})[0], 200)  # a small sister is fine
        facts = prashna.facts(lat(ME), TODAY)
        self.assertIn("teenager", prashna.prompt("x?", facts, TODAY, False))
        self.assertNotIn("teenager", prashna.prompt("x?", facts, TODAY))


if __name__ == "__main__":
    unittest.main()
