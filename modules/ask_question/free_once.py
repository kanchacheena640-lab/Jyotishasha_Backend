"""One free question per person, ever, on the website and in the app together.

The person is their email. Gmail dots and +tags reach the same inbox, so they count as the same person.
The app keeps its daily free question until ASKNOW_ONE_FREE=true; the website always works this way.
"""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.ask_question.models import AskFreeUse
from modules.auth.models import User

IST_OFFSET = timedelta(hours=5, minutes=30)


def enabled() -> bool:
    return os.getenv("ASKNOW_ONE_FREE", "").strip().lower() in ("1", "true", "yes", "on")


def email_key(email: str) -> str:
    name, _, domain = email.strip().lower().rpartition("@")
    name = name.split("+")[0]
    if domain in ("gmail.com", "googlemail.com"):
        name, domain = name.replace(".", ""), "gmail.com"
    return hashlib.sha256(f"{name}@{domain}".encode("utf-8")).hexdigest()


def person_key(user_id: int) -> str:
    email = db.session.query(User.email).filter(User.id == user_id).scalar()
    return email_key(email) if email else hashlib.sha256(f"user:{user_id}".encode("utf-8")).hexdigest()


def used(user_id: int) -> bool:
    return db.session.query(AskFreeUse.id).filter_by(person_key=person_key(user_id)).first() is not None


def birth_key(person: str, birth: dict) -> str:
    text = f"{person}|{birth['dob']}|{birth['tob']}|{float(birth['lat']):.2f}|{float(birth['lng']):.2f}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def claim(user_id: int, channel: str, commit: bool = True, birth: dict | None = None) -> None:
    """Raises ValueError if this person has already had the free question (also when two requests race)."""
    person = person_key(user_id)
    db.session.add(AskFreeUse(person_key=person, channel=channel,
                              birth_key=birth_key(person, birth) if birth and channel == "app" else None))
    try:
        db.session.commit() if commit else db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("free question already used")


def _row(user_id: int, lock: bool = False) -> AskFreeUse | None:
    query = AskFreeUse.query.filter_by(person_key=person_key(user_id))
    return query.populate_existing().with_for_update().first() if lock else query.first()


def set_verdict(user_id: int, matched: bool) -> None:
    """The app user's first word on each answer counts."""
    row = _row(user_id, lock=True)
    if row is not None and row.channel == "app":
        name = "retry_verdict" if row.retried_at else "verdict"
        if getattr(row, name) is None:
            setattr(row, name, "yes" if matched else "no")
    db.session.commit()  # also lets go of the row


def can_retry(user_id: int) -> bool:
    """The app's free answer did not match: one more is free, once, for corrected birth details."""
    row = _row(user_id)
    return bool(row and row.channel == "app" and row.verdict == "no" and row.retried_at is None)


def same_birth(user_id: int, birth: dict) -> bool:
    row = _row(user_id)
    return row is not None and row.birth_key == birth_key(row.person_key, birth)


def use_retry(user_id: int) -> None:
    """Inside the caller's transaction. Raises ValueError if it is used already."""
    row = _row(user_id, lock=True)
    if row is None or row.verdict != "no" or row.retried_at is not None:
        raise ValueError("no second try left")
    row.retried_at = datetime.utcnow()


def forget_birth(user_id: int) -> None:
    """Inside the caller's transaction."""
    AskFreeUse.query.filter_by(person_key=person_key(user_id)).update({"birth_key": None}, synchronize_session=False)


def release(user_id: int) -> None:
    AskFreeUse.query.filter_by(person_key=person_key(user_id)).delete(synchronize_session=False)
    db.session.commit()


def used_today_by_everyone() -> int:
    """Free answers given since midnight in India."""
    ist = datetime.utcnow() + IST_OFFSET
    midnight = ist.replace(hour=0, minute=0, second=0, microsecond=0) - IST_OFFSET
    return (AskFreeUse.query.filter(AskFreeUse.created_at >= midnight).count()
            + AskFreeUse.query.filter(AskFreeUse.retried_at >= midnight).count())
