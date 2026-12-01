"""Kharmas begins/ends become festival events that the vrat/festival push
path sends, opening the app's Kharmas page (data.screen = "kharmas")."""
import os
import sys
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.event_master import kharmas_boundary_events  # noqa: E402
from services.event_adapters.festival_adapter import normalize_event  # noqa: E402
from services.kharmas_engine import get_kharmas_intervals, IST  # noqa: E402
from services.notification_builder import build_event_content  # noqa: E402
from datetime import datetime  # noqa: E402


def _dhanu_2026():
    periods = get_kharmas_intervals(datetime(2026, 12, 1, tzinfo=IST), datetime(2027, 2, 1, tzinfo=IST))
    return next(p for p in periods if p["kind"] == "dhanu")


class KharmasPushTest(unittest.TestCase):
    def test_begin_event_on_ingress_day(self):
        start_day = _dhanu_2026()["start"].astimezone(IST).date()
        events = kharmas_boundary_events(start_day - timedelta(days=1))
        begins = [e for e in events if e["name_en"] == "Kharmas Begins"]
        self.assertEqual(len(begins), 1)
        self.assertEqual(begins[0]["date"], start_day.isoformat())
        self.assertEqual(begins[0]["meta"]["kind"], "dhanu")

    def test_end_event_on_ingress_day(self):
        end_day = _dhanu_2026()["end"].astimezone(IST).date()
        events = kharmas_boundary_events(end_day)
        self.assertEqual([e["name_en"] for e in events], ["Kharmas Ends"])
        self.assertEqual(events[0]["date"], end_day.isoformat())

    def test_quiet_days_have_no_event(self):
        start_day = _dhanu_2026()["start"].astimezone(IST).date()
        self.assertEqual(kharmas_boundary_events(start_day + timedelta(days=5)), [])

    def test_push_opens_kharmas_page(self):
        start_day = _dhanu_2026()["start"].astimezone(IST).date()
        raw = kharmas_boundary_events(start_day)[0]
        event = normalize_event(raw)
        self.assertEqual(event["type"], "festival")
        content = build_event_content(SimpleNamespace(
            type=event["type"], name=event["name"], id=11, date=start_day))
        self.assertEqual(content["data"], {"type": "event", "event_id": "11", "screen": "kharmas"})
        self.assertIn("jyotishasha.com/panchang/kharmas", content["body"])


if __name__ == "__main__":
    unittest.main()
