"""The app's switches for daily notifications: saved per user, and obeyed by the daily run. Local database only."""
import os
import unittest
import uuid
from datetime import date
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "postgresql://jyotishasha_dev@localhost:5432/jyotishasha_local")

from flask_jwt_extended import create_access_token  # noqa: E402

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from modules.auth.models import User  # noqa: E402
from modules.models_user import AppUser  # noqa: E402
from notifications import notification_prefs as np  # noqa: E402

ON = {"vrat": True, "panchang": True, "planets": True}


def note(kind, event_id="1", **data):
    return {"data": {"type": kind, "event_id": event_id, **data}}


class Wanted(unittest.TestCase):
    EVENTS = {1: SimpleNamespace(date=date(2027, 1, 3)), 2: SimpleNamespace(date=date(2027, 1, 3))}
    ALL = [note("event", "1", screen="ekadashi"), note("event", "2"), note("panchang"), note("panchak"),
           note("transit"), note("dasha_pre", "x_1"), note("dasha", "x_2"), note("inner_sky")]

    def kinds(self, **prefs):
        got = np.wanted(self.ALL, {**ON, "phone_dates": set(), **prefs}, self.EVENTS)
        return [n["data"]["type"] for n in got]

    def test_nobody_loses_anything_without_a_row(self):
        self.assertEqual(np.wanted(self.ALL, None, self.EVENTS), self.ALL)
        self.assertEqual(len(self.kinds()), 8)

    def test_each_switch(self):
        self.assertNotIn("event", self.kinds(vrat=False))
        self.assertEqual(self.kinds(panchang=False), ["event", "event", "transit", "dasha_pre", "dasha", "inner_sky"])
        self.assertEqual(self.kinds(planets=False), ["event", "event", "panchang", "panchak", "inner_sky"])

    def test_the_phone_reminds_of_the_ekadashi_but_not_of_the_festival(self):
        got = np.wanted(self.ALL, {**ON, "phone_dates": {"2027-01-03"}}, self.EVENTS)
        self.assertEqual([n["data"]["event_id"] for n in got if n["data"]["type"] == "event"], ["2"])


class Saved(unittest.TestCase):
    def setUp(self):
        self.ctx = app.app_context()
        self.ctx.push()
        uid = "prefs-" + uuid.uuid4().hex[:12]
        self.user = User(firebase_uid=uid, email=f"{uid}@example.test")
        self.app_user = AppUser(firebase_uid=uid)
        db.session.add_all([self.user, self.app_user])
        db.session.commit()
        self.headers = {"Authorization": "Bearer " + create_access_token(identity=str(self.user.id))}

    def tearDown(self):
        db.session.rollback()
        np.NotificationPrefs.query.filter_by(user_id=self.app_user.id).delete()
        db.session.delete(self.user)
        db.session.delete(self.app_user)
        db.session.commit()
        self.ctx.pop()

    def post(self, body, headers=None):
        return app.test_client().post("/api/user-notifications/prefs", json=body, headers=headers or self.headers)

    def test_saved_then_changed(self):
        body = {**ON, "phone_dates": ["2027-01-18", "2027-01-03", "2027-01-03"]}
        self.assertEqual(self.post(body).status_code, 200)
        self.assertEqual(np.load_all()[self.app_user.id], {**ON, "phone_dates": {"2027-01-03", "2027-01-18"}})
        self.assertEqual(self.post({**ON, "vrat": False, "phone_dates": []}).status_code, 200)
        db.session.expire_all()
        self.assertEqual(np.load_all()[self.app_user.id], {**ON, "vrat": False, "phone_dates": set()})

    def test_refused(self):
        for body in (None, [], {}, {**ON, "vrat": "no"}, {**ON, "phone_dates": ["tomorrow"]}, {**ON, "phone_dates": [5]},
                     {**ON, "phone_dates": "2027-01-03"}, {**ON, "phone_dates": ["2027-01-03"] * 61}):
            self.assertEqual(self.post(body).status_code, 400, body)
        self.assertEqual(app.test_client().post("/api/user-notifications/prefs", json=ON).status_code, 401)


if __name__ == "__main__":
    unittest.main()
