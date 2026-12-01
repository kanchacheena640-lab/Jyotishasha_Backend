"""Event pushes name the app's native page (data.screen) for linked vrats."""
import os
import sys
import unittest
from datetime import date
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.notification_builder import build_event_content  # noqa: E402
from notifications.campaign_service import APP_TARGETS  # noqa: E402


def _event(name):
    return SimpleNamespace(type="vrat", name=name, id=7, date=date.today())


class EventPushScreenTest(unittest.TestCase):
    def test_ekadashi_and_pradosh_carry_screen(self):
        self.assertEqual(build_event_content(_event("Mokshada Ekadashi"))["data"]["screen"], "ekadashi")
        self.assertEqual(build_event_content(_event("Som Pradosh Vrat"))["data"]["screen"], "pradosh")

    def test_other_vrats_have_no_screen(self):
        data = build_event_content(_event("Karwa Chauth"))["data"]
        self.assertNotIn("screen", data)
        self.assertEqual(data, {"type": "event", "event_id": "7"})

    def test_fcm_data_values_are_strings(self):
        for value in build_event_content(_event("Mokshada Ekadashi"))["data"].values():
            self.assertIsInstance(value, str)

    def test_campaign_targets_include_native_pages(self):
        for target in ("PANCHANG", "MUHURAT", "EKADASHI", "PRADOSH", "KHARMAS", "FOCUSED_REPORTS"):
            self.assertIn(target, APP_TARGETS)


if __name__ == "__main__":
    unittest.main()
