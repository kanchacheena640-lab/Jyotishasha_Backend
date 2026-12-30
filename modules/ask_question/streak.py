"""7 days in a row with the horoscope or Panchang open in the app, and a share on 2 of them, earn one question about the
past or the future.

A missed day starts again at 1. After day 7 the streak waits, day by day, for the missing share. A user never holds more than one earned question: if it is still unused when the next
streak is complete, no second one is added, the same one only stays open for another 7 days.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.ask_question.models import AskStreak

GOAL = 7
SHARE_GOAL = 2  # days with a share, so ten taps in one minute count once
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


def _done(row: AskStreak) -> bool:
    return row.days >= GOAL and row.shares >= SHARE_GOAL


def mark(user_id: int, day: date, shared: bool = False) -> None:
    """A share counts as the day's visit too."""
    row = db.session.get(AskStreak, user_id, with_for_update=True)
    if row is None:
        db.session.add(AskStreak(user_id=user_id, days=1, last_day=day, shares=int(shared), last_share=day if shared else None))
        try:
            db.session.commit()
        except IntegrityError:  # two screens opened at the same moment
            db.session.rollback()
        return
    was_done = _done(row)
    if day > row.last_day:
        if was_done or day - row.last_day != timedelta(days=1):
            row.days, row.shares, was_done = 1, 0, False
        else:
            row.days = min(row.days + 1, GOAL)
        row.last_day = day
    if shared and day == row.last_day and row.last_share != day and row.shares < SHARE_GOAL:
        row.shares += 1
        row.last_share = day
    if _done(row) and not was_done:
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
    if alive and _done(row) and not done_today:
        alive = False  # a new count starts today
    return {"days": row.days if alive else 0, "goal": GOAL, "done_today": done_today,
            "shares": row.shares if alive else 0, "share_goal": SHARE_GOAL,
            "shared_today": bool(alive and row.last_share == day), "reward": 1 if has_reward(row) else 0}
