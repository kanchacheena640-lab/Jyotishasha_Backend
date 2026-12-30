# modules/services/free_quota_service.py

"""
Free Daily Question Service (ChatPack 51 System)

Handles:
- Checking if user already used today's free question
- Creating entry if user has no record
- Marking today's free question as used

Depends on:
- modules/models_free_daily.py → FreeDailyQuestion table
"""

from datetime import date
from extensions import db
from modules.models_free_daily import FreeDailyQuestion
from modules.ask_question import free_once


def _today_str():
    """Returns YYYY-MM-DD string (IST not needed here because only date)."""
    return date.today().strftime("%Y-%m-%d")


def get_free_record(user_id):
    """
    Fetch user's free question record.
    If not found → create a new entry with empty last_used_date.
    """
    record = FreeDailyQuestion.query.filter_by(user_id=user_id).first()

    if not record:
        record = FreeDailyQuestion(
            user_id=user_id,
            last_used_date=None,
        )
        db.session.add(record)
        db.session.commit()

    return record


def has_free_quota(user_id):
    """
    Returns True if user has NOT used today's free question.
    Returns False if user already used it.
    """
    if free_once.enabled():
        return not free_once.used(user_id)
    record = get_free_record(user_id)
    today = _today_str()
    return record.last_used_date != today


def use_free_quota(user_id):
    """
    Marks today's free question as used.

    Returns (record, previous_last_used_date) -- the caller (chat_free())
    must hold onto previous_last_used_date and pass it to
    restore_free_quota() if the request that consumed this quota
    subsequently fails to deliver an answer. Capturing the exact prior
    value (rather than assuming "unset"/None) is what makes that
    restoration exact rather than a guess.
    """
    if free_once.enabled():
        free_once.claim(user_id, "app")
        return None, None
    record = get_free_record(user_id)
    # Requests run on threads: the row lock keeps two at the same moment from both getting today's answer.
    record = FreeDailyQuestion.query.filter_by(id=record.id).populate_existing().with_for_update().one()
    previous_last_used_date = record.last_used_date
    if previous_last_used_date == _today_str():
        db.session.rollback()
        raise ValueError("free question already used today")
    record.last_used_date = _today_str()
    db.session.commit()
    return record, previous_last_used_date


def restore_free_quota(user_id, previous_last_used_date):
    """
    Ask Now Credit Safety -- exact compensation for use_free_quota().

    Reverts last_used_date to whatever it was immediately before THIS
    request's own use_free_quota() call. Callers must only invoke this
    after confirming their own use_free_quota() call actually ran (never
    speculatively) -- it is not a generic "reset today's usage" and must
    not be called on any path that didn't itself consume the quota.
    """
    if free_once.enabled():
        free_once.release(user_id)
        return None
    record = get_free_record(user_id)
    record.last_used_date = previous_last_used_date
    db.session.commit()
    return record


def get_free_quota_status(user_id):
    """
    Helper for Postman tests:
    Returns:
        {
            "user_id": ..,
            "used_today": True/False,
            "last_used_date": "YYYY-MM-DD" or None
        }
    """
    if free_once.enabled():
        return {"user_id": user_id, "used_today": free_once.used(user_id), "last_used_date": None}
    record = get_free_record(user_id)
    today = _today_str()

    return {
        "user_id": user_id,
        "used_today": (record.last_used_date == today),
        "last_used_date": record.last_used_date,
    }
