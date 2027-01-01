"""What the daily pushes did, for the owner's /admin/daily-push page: what went out, when, to how many phones, how many opened it.

Counts come from activity_events: notification_sent is written for a push that Google accepted, notification_opened
by the app on a tap. Both carry the same notification_id. Campaigns sent by hand are not here (/admin/notifications).
"""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import text

from extensions import db
from services.relative_day import IST

# One row per push: the same vrat or planet move is one push, whatever its language or house.
# Dasha notices have an id per person, so they count together.
_PUSHES = text("""
WITH sent AS (
    SELECT entity_id, profile_id, occurred_at, notification_context->>'slot' AS slot,
           notification_context->>'notification_id' AS nid
    FROM activity_events
    WHERE event_name = 'notification_sent' AND source = 'event_scheduler' AND environment = :env
      AND occurred_at >= :start AND occurred_at < :end
), opened AS (
    SELECT DISTINCT notification_context->>'notification_id' AS nid
    FROM activity_events
    WHERE event_name = 'notification_opened' AND environment = :env AND occurred_at >= :start
)
SELECT (s.occurred_at AT TIME ZONE 'Asia/Kolkata')::date AS day, s.slot, n.data->>'type' AS kind,
       CASE WHEN n.data->>'type' LIKE 'dasha%' THEN '' ELSE n.data->>'event_id' END AS event,
       max(n.data->>'planet') AS planet,
       mode() WITHIN GROUP (ORDER BY n.title) AS title, mode() WITHIN GROUP (ORDER BY n.body) AS body,
       min(s.occurred_at) AS first_at, max(s.occurred_at) AS last_at,
       count(DISTINCT s.profile_id) AS people, count(DISTINCT s.profile_id) FILTER (WHERE o.nid IS NOT NULL) AS opened
FROM sent s
LEFT JOIN user_notifications n ON n.id::text = s.entity_id
LEFT JOIN opened o ON o.nid = s.nid
GROUP BY 1, 2, 3, 4
ORDER BY min(s.occurred_at) DESC
""")

_PEOPLE = text("""
WITH sent AS (
    SELECT profile_id, notification_context->>'notification_id' AS nid FROM activity_events
    WHERE event_name = 'notification_sent' AND source = 'event_scheduler' AND environment = :env
      AND occurred_at >= :start AND occurred_at < :end
)
SELECT count(*) AS sent, count(DISTINCT s.profile_id) AS people, count(DISTINCT o.nid) AS opened,
       count(DISTINCT s.profile_id) FILTER (WHERE o.nid IS NOT NULL) AS openers
FROM sent s
LEFT JOIN (SELECT DISTINCT notification_context->>'notification_id' AS nid FROM activity_events
           WHERE event_name = 'notification_opened' AND environment = :env AND occurred_at >= :start) o ON o.nid = s.nid
""")


def report(first: date, last: date, env: str = "production") -> dict:
    """From the start of `first` to the end of `last`, days in India."""
    span = {
        "env": env,
        "start": datetime.combine(first, time(), IST).astimezone(timezone.utc),
        "end": datetime.combine(last + timedelta(days=1), time(), IST).astimezone(timezone.utc),
    }
    total = db.session.execute(_PEOPLE, span).mappings().one()
    rows = []
    for r in db.session.execute(_PUSHES, span).mappings():
        rows.append({
            "day": r["day"].isoformat(), "slot": r["slot"], "kind": r["kind"], "planet": r["planet"],
            "title": r["title"], "body": r["body"], "people": r["people"], "opened": r["opened"],
            "first_at": r["first_at"].astimezone(IST).strftime("%H:%M"),
            "last_at": r["last_at"].astimezone(IST).strftime("%H:%M"),
        })
    return {"total": dict(total), "pushes": rows}
