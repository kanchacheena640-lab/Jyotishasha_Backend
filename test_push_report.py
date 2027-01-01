"""The owner's daily-push page: one row per push, people counted once, opens joined by notification id. Local database only."""
import os
import unittest
import uuid
from datetime import date, datetime, timedelta
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://jyotishasha_dev@localhost:5432/jyotishasha_local")

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from modules.models_activity_events import ActivityEvent  # noqa: E402
from notifications.notification_models import UserNotification  # noqa: E402
from services import push_report  # noqa: E402
from services.push_report import IST  # noqa: E402

DAY = date(2020, 3, 10)  # before any real row


class PushReport(unittest.TestCase):
    def setUp(self):
        self.ctx = app.app_context()
        self.ctx.push()

    def tearDown(self):
        db.session.rollback()
        self.ctx.pop()

    def event(self, name, at, nid, profile, entity, **extra):
        db.session.add(ActivityEvent(
            event_id=uuid.uuid4(), event_name=name, event_version=1, occurred_at=at, recorded_at=at, profile_id=profile,
            platform="android", source=extra.pop("source", "event_scheduler"), environment="local",
            entity_type="notification", entity_id=str(entity), properties={},
            notification_context={"notification_id": nid, "slot": extra.pop("slot", "evening")}))

    def push(self, profile, title, data, hour, opened=False, **extra):
        n = UserNotification(user_id=profile, title=title, body="b", data=data)
        db.session.add(n)
        db.session.flush()
        at, nid = datetime(DAY.year, DAY.month, DAY.day, hour, 7, tzinfo=IST), uuid.uuid4().hex
        self.event("notification_sent", at, nid, profile, n.id, **extra)
        if opened:  # a second tap must not count twice
            for minutes in (5, 9):
                self.event("notification_opened", at + timedelta(minutes=minutes), nid, profile, n.id, source="app")
        db.session.flush()

    def test_rows_and_total(self):
        sun = {"type": "transit", "event_id": "5", "planet": "Sun"}
        self.push(1, "Next Ekadashi", {"type": "event", "event_id": "4"}, 18, opened=True)
        self.push(2, "Next Ekadashi", {"type": "event", "event_id": "4"}, 18)
        self.push(3, "अगली एकादशी", {"type": "event", "event_id": "4"}, 18)
        self.push(1, "Alert from Astrologer", {**sun, "house": "4"}, 18)
        self.push(2, "Alert from Astrologer", {**sun, "house": "7"}, 18, opened=True)
        self.push(1, "Your Dasha", {"type": "dasha_pre", "event_id": "a"}, 6, slot="morning")
        self.push(2, "Your Dasha", {"type": "dasha_pre", "event_id": "b"}, 6, slot="morning")
        self.push(9, "Campaign", {"type": "x", "event_id": "9"}, 18, source="campaign")
        got = push_report.report(DAY, DAY, "local")
        self.assertEqual(got["total"], {"sent": 7, "people": 3, "opened": 2, "openers": 2})
        rows = {r["title"]: (r["people"], r["opened"], r["slot"], r["first_at"]) for r in got["pushes"]}
        self.assertEqual(rows, {"Next Ekadashi": (3, 1, "evening", "18:07"), "Alert from Astrologer": (2, 1, "evening", "18:07"),
                                "Your Dasha": (2, 0, "morning", "06:07")})
        self.assertEqual(push_report.report(DAY + timedelta(days=1), DAY + timedelta(days=1), "local")["pushes"], [])

    def test_the_route_is_for_the_owner_and_checks_dates(self):
        client = app.test_client()
        self.assertIn(client.get("/admin/api/daily-push").status_code, (401, 403))
        with mock.patch.dict(os.environ, {"ADMIN_BRIDGE_SECRET": "t" * 40}):
            key = {"X-Admin-Bridge-Key": "t" * 40}
            self.assertEqual(client.get("/admin/api/daily-push?from=2020-03-01&to=2020-03-10", headers=key).status_code, 200)
            for bad in ("from=x", "from=2020-03-10&to=2020-03-01", "from=2019-01-01&to=2020-03-01"):
                self.assertEqual(client.get(f"/admin/api/daily-push?{bad}", headers=key).status_code, 400)


if __name__ == "__main__":
    unittest.main()
