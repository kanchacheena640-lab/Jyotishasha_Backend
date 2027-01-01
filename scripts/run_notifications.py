"""The daily notification runs at 06:07, 17:07 and 18:07 IST. scripts/campaign_worker_runner.py starts them:
its Render cron wakes every 15 minutes and is on time (GitHub's schedule was 5 to 8 hours late).

    python scripts/run_notifications.py            the run that is due at this hour
    python scripts/run_notifications.py morning    a given run, by hand

Running one twice is safe: every send is logged per user and run (NotificationLog).
"""
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Hour of the run in UTC. A run that starts late but within its hour is still the right one.
SLOTS = {0: "morning", 11: "dismiss_panchang", 12: "evening"}


def due_slot(args, now: datetime) -> str:
    slot = args[0] if args else SLOTS.get(now.hour, "")
    if slot not in SLOTS.values():
        raise SystemExit(f"No notification run is due: args={args} UTC hour={now.hour}")
    return slot


def slot_at_tick(now: datetime):
    """The run for this wake-up of the 15-minute cron (minutes 7, 22, 37, 52), or None: once, at :37."""
    return SLOTS.get(now.hour) if 30 <= now.minute < 50 else None


def main() -> None:
    slot = due_slot(sys.argv[1:], datetime.now(timezone.utc))
    os.environ["NOTIFICATION_SLOT"] = slot
    if os.getenv("RENDER"):  # set by Render on every service; there this is always the live database
        os.environ.setdefault("ACTIVITY_EVENTS_ENVIRONMENT", "production")
    from services.event_scheduler import run_daily_event_job, run_panchang_dismiss_job

    (run_panchang_dismiss_job if slot == "dismiss_panchang" else run_daily_event_job)()


if __name__ == "__main__":
    main()
