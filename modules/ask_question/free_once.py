"""One free question per person, ever: in the app per email, on the website per visitor and per birth details.

Website visitors and app users are separate. Gmail dots and +tags reach the same inbox, so they count as one person.
A cleared browser makes a new visitor, so the birth details are remembered too (only as a hash).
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


def birth_key(birth: dict) -> str:
    text = f"birth:{birth['dob']}:{birth['tob']}:{birth['lat']:.1f}:{birth['lng']:.1f}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def birth_used(birth: dict) -> bool:
    return db.session.query(AskFreeUse.id).filter_by(person_key=birth_key(birth)).first() is not None


def claim(user_id: int, channel: str, commit: bool = True, birth: dict | None = None) -> None:
    """Raises ValueError if this person has already had the free question (also when two requests race)."""
    db.session.add(AskFreeUse(person_key=person_key(user_id), channel=channel))
    if birth is not None:
        db.session.add(AskFreeUse(person_key=birth_key(birth), channel="birth"))
    try:
        db.session.commit() if commit else db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("free question already used")


def release(user_id: int) -> None:
    AskFreeUse.query.filter_by(person_key=person_key(user_id)).delete(synchronize_session=False)
    db.session.commit()


def used_today_by_everyone() -> int:
    """Free answers given since midnight in India."""
    ist = datetime.utcnow() + IST_OFFSET
    midnight = ist.replace(hour=0, minute=0, second=0, microsecond=0) - IST_OFFSET
    return AskFreeUse.query.filter(AskFreeUse.created_at >= midnight, AskFreeUse.channel != "birth").count()
