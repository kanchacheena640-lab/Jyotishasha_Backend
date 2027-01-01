"""The daily notifications: one language per message, the right run for the hour, one send a day."""
import os
import re
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost/x")

import yaml  # noqa: E402

from scripts import campaign_worker_runner  # noqa: E402
from scripts.run_notifications import due_slot, slot_at_tick  # noqa: E402
from services import notification_builder as nb, push_texts as pt  # noqa: E402
from services.ekadashi_engine import EKADASHI_MAP  # noqa: E402
from services.relative_day import TODAY, TOMORROW  # noqa: E402

LATIN, HINDI = re.compile("[A-Za-z]"), re.compile("[\u0900-\u097f]")
NAMES = list(pt.EVENT_HI) + [f"{en} Ekadashi" for en, _ in EKADASHI_MAP.values()] + [
    "Padmini Ekadashi Ekadashi", "Parama Ekadashi Ekadashi", "Trisparsha Mahadwadashi, Yogini Ekadashi"]


def _today():
    return datetime.now(nb.IST).date()


class PushTexts(unittest.TestCase):
    def check(self, texts, lang):
        for t in texts:
            self.assertTrue(t)
            self.assertIsNone((LATIN if lang == "hi" else HINDI).search(t), t)

    def test_one_language_in_every_message(self):
        for lang in ("en", "hi"):
            for name in NAMES:
                self.check(pt.event_text(name, TOMORROW, lang), lang)
            for maha in pt.PLANET_HI:
                self.check(pt.dasha_soon_text(maha, "Sun", date(2027, 5, 23), lang), lang)
                self.check(pt.dasha_started_text(maha, "Moon", lang), lang)
            for m in range(1, 13):
                self.check(pt.month_text(date(2027, m, 1), lang), lang)
            self.check(pt.panchak_text(TODAY, lang), lang)
            for planet in pt.PLANET_HI:
                for house in range(1, 13):
                    self.check(pt.transit_text(planet, house, lang), lang)
        self.check(pt.panchang_text("Dvadashi", "11:50 to 12:30", "09:00 to 10:30", "hi"), "hi")

    def test_names(self):
        self.assertEqual(pt.event_text("Mokshada Ekadashi", TOMORROW, "hi", date(2026, 12, 20)),
                         ("अगली एकादशी", "मोक्षदा एकादशी · कल, 20-12-2026"))
        self.assertEqual(pt.event_name("Trisparsha Mahadwadashi, Yogini Ekadashi", "hi"), "योगिनी एकादशी")
        self.assertEqual(pt.event_name("Padmini Ekadashi Ekadashi", "en"), "Padmini Ekadashi")
        self.assertEqual(pt.event_name("Padmini Ekadashi Ekadashi", "hi"), "पद्मिनी एकादशी")

    def test_a_missing_time_is_left_out(self):
        body = pt.panchang_text("Dashami", None, "12:00 - 13:30", "en")[1]
        self.assertEqual(body, "Tithi: Dashami\nRahu Kaal: 12:00 - 13:30")

    def test_unknown_language_is_english(self):
        for lang, want in ((None, "en"), ("hi", "hi"), ("HI ", "hi"), ("ta", "en")):
            self.assertEqual(pt.lang_of(SimpleNamespace(lang=lang)), want)


class Selection(unittest.TestCase):
    def notifications(self, slot, lang="hi", events=(), **context):
        ctx = {"transit": {}, "dasha_pre": {}, "dasha_today": {}, "new_month": {}, "panchak_running": {}, **context}
        with mock.patch.dict(os.environ, {"NOTIFICATION_SLOT": slot}):
            return nb.get_user_notifications(SimpleNamespace(id=7, lang=lang), list(events), context=ctx)

    def test_a_new_phase_is_told_once_in_the_morning(self):
        ctx = dict(dasha_pre={7: [{"mahadasha": "Rahu", "antardasha": "Sun", "start_date": date(2027, 5, 23)}]},
                   dasha_today={7: [{"mahadasha": "Rahu", "antardasha": "Moon"}]})
        soon, started = self.notifications("morning", **ctx)
        self.assertEqual(soon["body"], "राहु महादशा, सूर्य अंतर्दशा · 23-05-2027 से शुरू")
        self.assertEqual(soon["data"]["start_date"], "2027-05-23")
        self.assertEqual({soon["data"]["screen"], started["data"]["screen"]}, {"dasha"})
        self.assertEqual(self.notifications("evening", **ctx), [])

    def test_members_hear_of_the_new_month(self):
        n, = self.notifications("morning", "en", new_month={7: date(2027, 1, 1)})
        self.assertEqual((n["title"], n["data"]["event_id"]), ("Your January is ready", "2027_01"))
        self.assertEqual(self.notifications("morning", new_month={8: date(2027, 1, 1)}), [])

    def test_events_follow_the_language_and_the_run(self):
        def event(i, kind, name, days):
            return SimpleNamespace(id=i, type=kind, name=name, date=_today() + timedelta(days=days), meta={})

        events = [event(1, "vrat", "Jaya Ekadashi", 0), event(2, "vrat", "Shukla Pradosh Vrat", 1),
                  event(3, "panchak", "Panchak Active", 0), event(4, "panchak", "Panchak Active", 1)]
        running = {3: False, 4: False}
        titles = lambda slot: [n["title"] for n in self.notifications(slot, events=events, panchak_running=running)]
        self.assertEqual(titles("morning"), [])
        self.assertEqual(titles("evening"), ["अगला प्रदोष", "पंचक"])

    def test_gochar_is_an_alert_from_the_astrologer_but_not_the_moon(self):
        def found(planet):
            e = SimpleNamespace(id=5, type="transit", name=planet, date=_today() + timedelta(days=1), meta={})
            return self.notifications("evening", events=[e], transit={5: {7: [{"planet": planet, "house": 4}]}})

        n, = found("Venus")
        self.assertEqual(n["title"], "ज्योतिषी का अलर्ट")
        self.assertIn("शुक्र कल आपके चौथे भाव में आएगा", n["body"])
        self.assertEqual(found("Moon"), [])


class Schedule(unittest.TestCase):
    def test_the_worker_cron_starts_each_run_once_and_on_time(self):
        services = yaml.safe_load(open("render.yaml", encoding="utf-8"))["services"]
        cron = next(s for s in services if s["name"] == "jyotishasha-campaign-c-worker")
        minutes = [int(m) for m in cron["schedule"].split()[0].split(",")]
        ticks = [datetime(2027, 1, 1, h, m, tzinfo=timezone.utc) for h in range(24) for m in minutes]
        runs = [(slot_at_tick(t), t.astimezone(nb.IST).strftime("%H:%M")) for t in ticks if slot_at_tick(t)]
        self.assertEqual(runs, [("morning", "06:07"), ("dismiss_panchang", "17:07"), ("evening", "18:07")])

    def test_daily_runs_and_campaigns_do_not_stop_each_other(self):
        due = datetime(2027, 1, 1, 0, 37, tzinfo=timezone.utc)
        with mock.patch.object(campaign_worker_runner.subprocess, "run", side_effect=OSError) as started:
            self.assertEqual(campaign_worker_runner.run_due_daily_notifications(due), 1)
            self.assertEqual(started.call_args[0][0][-1], "morning")
            self.assertEqual(campaign_worker_runner.run_due_daily_notifications(due.replace(minute=52)), 0)
            self.assertEqual(started.call_count, 1)

    def test_other_hours_need_a_named_run(self):
        noon = datetime(2027, 1, 1, 6, tzinfo=timezone.utc)
        self.assertEqual(due_slot(["evening"], noon), "evening")
        for args in ([], ["night"]):
            with self.assertRaises(SystemExit):
                due_slot(args, noon)


if __name__ == "__main__":
    unittest.main()
