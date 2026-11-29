from datetime import datetime, timedelta, timezone
from models import AstroEvent
from firebase_admin import messaging
from collections import Counter, defaultdict

# 🔥 GLOBAL IST
IST = timezone(timedelta(hours=5, minutes=30))


# -------------------------------
# 🔹 GET TODAY DATE
# -------------------------------
def get_today_date():
    return datetime.now(IST).date()


# -------------------------------
# 🔹 SAME-DAY EVENTS
# -------------------------------
def get_today_notifications():
    today = get_today_date()

    return AstroEvent.query.filter(
        AstroEvent.date == today
    ).all()


# -------------------------------
# 🔹 BUILD NOTIFICATIONS
# -------------------------------
def build_notifications(target_date=None):
    notifications = []

    if not target_date:
        target_date = get_today_date()

    print(f"\n🧪 TARGET DATE: {target_date}")

    # 🔹 GET TODAY EVENTS
    today_events = AstroEvent.query.filter(
        AstroEvent.date == target_date
    ).all()

    print(f"🧪 Today events count: {len(today_events)}")

    # 🔹 GET PRE-EVENTS
    all_db_events = AstroEvent.query.all()
    print(f"🧪 Total DB events: {len(all_db_events)}")

    pre_events = []

    for event in all_db_events:
        if event.notify_before_days is None:
            continue

        try:
            event_date = event.date

            if isinstance(event_date, str):
                event_date = datetime.strptime(event_date, "%Y-%m-%d").date()

            notify_date = event_date - timedelta(days=event.notify_before_days)

            if notify_date == target_date:
                print(f"📅 Pre-event matched: {event.name}")
                pre_events.append(event)

        except Exception as e:
            print(f"❌ Pre-event error (event {event.id}): {str(e)}")

    print(f"🧪 Pre events count: {len(pre_events)}")

    # 🔹 MERGE
    all_events = today_events + pre_events
    print(f"🧪 Total events after merge: {len(all_events)}")

    all_events = deduplicate_events(all_events)
    print(f"🧪 After dedup: {len(all_events)}")

    all_events = sort_by_priority(all_events)

    # 🔹 BUILD NOTIFICATIONS
    for e in all_events:
        event_type = (e.type or "").lower().strip()

        print(f"🔍 Processing: {e.name} | type={event_type}")

        # 🔥 ONLY VALIDATION (no normalization here)
        if event_type not in ["festival", "vrat", "transit", "muhurat"]:
            print(f"⛔ Skipped (invalid type): {e.type}")
            continue

        # 🔥 safe date handling
        event_date = e.date
        if isinstance(event_date, str):
            event_date = datetime.strptime(event_date, "%Y-%m-%d").date()

        is_today = (event_date == target_date)

        print(f"✅ Adding notification: {e.name} | type={event_type} | is_today={is_today}")

        notifications.append({
            "title": f"{e.name} {'Today 🪔' if is_today else 'Tomorrow 🔔'}",
            "body": f"{e.name} का {'आज विशेष महत्व है' if is_today else 'कल है, अभी तैयारी करें'}",
            "data": {
                "type": event_type,
                "event_id": str(e.id),
                "date": str(event_date)
            }
        })

    print(f"🧪 FINAL notifications built: {len(notifications)}\n")

    return notifications
# -------------------------------
# 🔹 DEDUPLICATION
# -------------------------------
def deduplicate_events(events):
    seen = set()
    unique = []

    for e in events:
        key = (e.name, e.date, e.type)

        if key not in seen:
            seen.add(key)
            unique.append(e)

    return unique


# -------------------------------
# 🔹 PRIORITY SORT
# -------------------------------
PRIORITY_ORDER = {
    "festival": 1,
    "vrat": 2,
    "transit": 3,
    "muhurat": 4,
}

def sort_by_priority(events):
    return sorted(
        events,
        key=lambda e: PRIORITY_ORDER.get(
            (e.type or "").lower().strip(), 
            99
        )
    )

# -------------------------------
# 🔹 SEND PUSH
# -------------------------------
class FcmDeliveryBatch:
    """Track rejected tokens and aggregate counts for one scheduler execution."""

    def __init__(self):
        self.rejected_tokens = set()
        self.counts = Counter({
            "attempts": 0,
            "accepted": 0,
            "invalid_token": 0,
            "other_attempt_failure": 0,
            "other_failure": 0,
            "skipped_invalid": 0,
            "cleanup_cleared": 0,
            "cleanup_no_match": 0,
            "cleanup_error": 0,
        })

    def log_summary(self, job):
        counts = " ".join(f"{name}={count}" for name, count in self.counts.items())
        print(f"FCM delivery summary job={job} {counts}")


def _send_fcm(message, app_user_id, batch, max_attempts):
    from notifications.firebase_transport import clear_invalid_fcm_token, is_invalid_token_error

    token = message.token
    if token in batch.rejected_tokens:
        batch.counts["skipped_invalid"] += 1
        return False

    for _ in range(max_attempts):
        batch.counts["attempts"] += 1
        try:
            messaging.send(message)
        except Exception as exc:
            if not is_invalid_token_error(exc):
                batch.counts["other_attempt_failure"] += 1
                continue

            batch.rejected_tokens.add(token)
            batch.counts["invalid_token"] += 1
            if app_user_id is not None:
                try:
                    cleared = clear_invalid_fcm_token(app_user_id, token)
                except Exception:
                    batch.counts["cleanup_error"] += 1
                else:
                    outcome = "cleanup_cleared" if cleared else "cleanup_no_match"
                    batch.counts[outcome] += 1
            return False

        batch.counts["accepted"] += 1
        return True

    batch.counts["other_failure"] += 1
    return False


def send_push_notification(token, title, body, data=None, android_tag=None, *, app_user_id=None, batch=None):
    """Send a visible push, preserving the existing boolean result."""
    if not token:
        return False

    if batch is None:
        batch = FcmDeliveryBatch()
        job = "visible_push"
    else:
        job = None

    try:
        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            data={key: str(value) for key, value in (data or {}).items()},
            token=token,
            android=(
                messaging.AndroidConfig(notification=messaging.AndroidNotification(tag=android_tag))
                if android_tag else None
            ),
        )
        return _send_fcm(message, app_user_id, batch, max_attempts=2)
    except Exception:
        batch.counts["other_failure"] += 1
        return False
    finally:
        if job:
            batch.log_summary(job)


# -------------------------------
# SEND DATA-ONLY (silent) NOTIFICATION
# -------------------------------
def send_data_only_notification(token, data=None, *, app_user_id=None, batch=None):
    """Send a data-only message without a visible notification payload."""
    if not token:
        return False

    if batch is None:
        batch = FcmDeliveryBatch()
        job = "data_only"
    else:
        job = None

    try:
        message = messaging.Message(
            data={key: str(value) for key, value in (data or {}).items()},
            token=token,
        )
        return _send_fcm(message, app_user_id, batch, max_attempts=1)
    except Exception:
        batch.counts["other_failure"] += 1
        return False
    finally:
        if job:
            batch.log_summary(job)


# -------------------------------
# 🔹 SEND TOPIC NOTIFICATION
# -------------------------------
def send_topic_notification(topic, title, body, data=None):
    try:
        safe_data = {k: str(v) for k, v in (data or {}).items()}
        
        message = messaging.Message(
            notification=messaging.Notification(
                title=title,
                body=body
            ),
            data=safe_data,
            topic=topic
        )

        response = messaging.send(message)
        print(f"✅ Topic Sent → {topic} | {response}")
        return True

    except Exception as e:
        print(f"❌ Topic send error: {str(e)}")
        return False
