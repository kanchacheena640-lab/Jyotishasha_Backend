"""7 days in a row with the horoscope or Panchang open in the app earn one question, about the past or the future.

A missed day starts again at 1. A user never holds more than one earned question: if it is still unused when the next
streak is complete, no second one is added, the same one only stays open for another 7 days.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.ask_question.models import AskStreak

GOAL = 7
REWARD_DAYS = 7
IST_OFFSET = timedelta(hours=5, minutes=30)


def user_day(value) -> date:
    """The phone's own date. It must be a date that some place on earth has right now, otherwise India's date counts."""
    now = datetime.utcnow()
    try:
        day = date.fromisoformat(str(value))
    except ValueError:
        day = None
    if day and (now - timedelta(hours=12)).date() <= day <= (now + timedelta(hours=14)).date():
        return day
    return (now + IST_OFFSET).date()


def mark(user_id: int, day: date) -> None:
    row = db.session.get(AskStreak, user_id, with_for_update=True)
    if row is None:
        db.session.add(AskStreak(user_id=user_id, days=1, last_day=day))
        try:
            db.session.commit()
        except IntegrityError:  # two screens opened at the same moment
            db.session.rollback()
        return
    if day > row.last_day:
        row.days = row.days % GOAL + 1 if day - row.last_day == timedelta(days=1) else 1
        row.last_day = day
        if row.days == GOAL:
            row.reward_until = datetime.utcnow() + timedelta(days=REWARD_DAYS, hours=24)
    db.session.commit()  # also lets go of the row


def has_reward(row: AskStreak | None) -> bool:
    return bool(row and row.reward_until and row.reward_until > datetime.utcnow())


def use_reward(user_id: int) -> bool:
    """Inside the caller's transaction."""
    row = db.session.get(AskStreak, user_id, with_for_update=True, populate_existing=True)
    if not has_reward(row):
        return False
    row.reward_until = None
    return True


def status(user_id: int, day: date) -> dict:
    row = db.session.get(AskStreak, user_id)
    alive = row is not None and day - row.last_day <= timedelta(days=1)
    done_today = row is not None and row.last_day >= day
    days = row.days if alive else 0
    return {"days": 0 if days == GOAL and not done_today else days, "goal": GOAL, "done_today": done_today,
            "reward": 1 if has_reward(row) else 0}
