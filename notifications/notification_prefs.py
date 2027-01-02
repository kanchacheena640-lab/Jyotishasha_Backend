"""Which daily notifications a user wants: the switches on the app's page "Reminders and notifications"."""
from datetime import date

from sqlalchemy.dialects.postgresql import JSON

from extensions import db

# The switch that each kind of daily notification belongs to. A kind not named here is always sent.
SWITCH = {
    "event": "vrat",
    "panchang": "panchang",
    "panchak": "panchang",
    "transit": "planets",
    "dasha": "planets",
    "dasha_pre": "planets",
}
SWITCHES = ("vrat", "panchang", "planets")
MAX_DATES = 60


class NotificationPrefs(db.Model):
    """No row: everything is on. `phone_dates` are vrat days the phone itself reminds of."""

    __tablename__ = "notification_prefs"

    user_id = db.Column(db.Integer, primary_key=True, autoincrement=False)  # app_users.id
    vrat = db.Column(db.Boolean, nullable=False, default=True)
    panchang = db.Column(db.Boolean, nullable=False, default=True)
    planets = db.Column(db.Boolean, nullable=False, default=True)
    phone_dates = db.Column(JSON, nullable=False, default=list)


def clean(body):
    """The four values out of the app's message, or None when it is not one."""
    if not isinstance(body, dict) or not all(isinstance(body.get(k), bool) for k in SWITCHES):
        return None
    dates = body.get("phone_dates", [])
    if not isinstance(dates, list) or len(dates) > MAX_DATES:
        return None
    try:
        dates = sorted({date.fromisoformat(d).isoformat() for d in dates})
    except (TypeError, ValueError):
        return None
    return {**{k: body[k] for k in SWITCHES}, "phone_dates": dates}


def save(user_id, values):
    db.session.merge(NotificationPrefs(user_id=user_id, **values))
    db.session.commit()


def load_all():
    """Every saved row by user id, for one run of the daily job. A failure here must not stop the notifications."""
    try:
        return {p.user_id: {**{k: getattr(p, k) for k in SWITCHES}, "phone_dates": set(p.phone_dates or ())}
                for p in NotificationPrefs.query.all()}
    except Exception as e:  # the cron can be newer than the database for a few minutes
        db.session.rollback()
        print(f"❌ Notification prefs not read: {e} (sending to all)")
        return {}


def wanted(notifications, prefs, events_by_id):
    """`notifications` without what the user switched off or the phone reminds of by itself."""
    if not prefs:
        return notifications
    return [n for n in notifications if _wants(n.get("data") or {}, prefs, events_by_id)]


def _wants(data, prefs, events_by_id):
    kind = data.get("type")
    if kind in SWITCH and not prefs[SWITCH[kind]]:
        return False
    # Only the Ekadashi or Pradosh itself: a festival on the same day is still news.
    if kind == "event" and data.get("screen") in ("ekadashi", "pradosh"):
        event_id = str(data.get("event_id") or "")
        event = events_by_id.get(int(event_id)) if event_id.isdigit() else None
        return event is None or str(event.date) not in prefs["phone_dates"]
    return True
