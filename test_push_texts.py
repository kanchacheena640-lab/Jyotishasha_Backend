"""The daily notifications: one language per message, the right run for the hour, one send a day."""
import os
import re
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost/x")

import yaml  # noqa: E402

from scripts.run_notifications import due_slot  # noqa: E402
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
                for kind in pt.EVENT_BODY:
                    self.check(pt.event_text(name, TOMORROW, kind, lang), lang)
            for maha in pt.PLANET_HI:
                self.check(pt.dasha_soon_text(maha, "Sun", date(2027, 5, 23), lang), lang)
                self.check(pt.dasha_started_text(maha, "Moon", lang), lang)
            for m in range(1, 13):
                self.check(pt.month_text(date(2027, m, 1), lang), lang)
            self.check(pt.panchak_text(TODAY, lang), lang)
        self.check(pt.panchang_text("Dvadashi", "11:50 to 12:30", "09:00 to 10:30", "hi"), "hi")

    def test_names(self):
        self.assertEqual(pt.event_text("Mokshada Ekadashi", TOMORROW, "ekadashi", "hi")[0], "कल मोक्षदा एकादशी")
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
        self.assertEqual(soon["body"], "राहु महादशा, सूर्य अंतर्दशा 23-05-2027 से शुरू होगी। देखिए क्या बदलेगा।")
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
        self.assertEqual(titles("morning"), ["आज जया एकादशी", "आज से पंचक"])
        self.assertEqual(titles("evening"), ["कल शुक्ल प्रदोष व्रत", "कल से पंचक"])


class Schedule(unittest.TestCase):
    def test_the_cron_hours_name_the_run(self):
        services = yaml.safe_load(open("render.yaml", encoding="utf-8"))["services"]
        cron = next(s for s in services if s["name"] == "jyotishasha-daily-notifications")
        minute, hours = cron["schedule"].split()[:2]
        ist = {}
        for hour in hours.split(","):
            at = datetime(2027, 1, 1, int(hour), int(minute), tzinfo=timezone.utc)
            ist[due_slot([], at)] = at.astimezone(nb.IST).strftime("%H:%M")
        self.assertEqual(ist, {"morning": "06:00", "dismiss_panchang": "17:00", "evening": "18:00"})

    def test_other_hours_need_a_named_run(self):
        noon = datetime(2027, 1, 1, 6, tzinfo=timezone.utc)
        self.assertEqual(due_slot(["evening"], noon), "evening")
        for args in ([], ["night"]):
            with self.assertRaises(SystemExit):
                due_slot(args, noon)

    def test_github_no_longer_runs_it_by_itself(self):
        spec = yaml.safe_load(open(".github/workflows/notifications.yml", encoding="utf-8"))
        self.assertEqual(list(spec[True]), ["workflow_dispatch"])  # yaml reads the key "on" as True


if __name__ == "__main__":
    unittest.main()
