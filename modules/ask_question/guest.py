"""The website has no login. A visitor who asks gets a guest account of their own, separate from the app's users.

The token of that account stays in the visitor's browser and opens only the question page's API (routes/routes_ask.py).
Before buying, the visitor leaves a phone number or an email. It is only kept to help a buyer: it is not proven, so it
never opens an account.
"""
from __future__ import annotations

import re
import uuid

from flask import current_app
from itsdangerous import BadSignature, URLSafeTimedSerializer

from extensions import db
from modules.ask_question.models import AskBuyer
from modules.auth.models import User
from modules.consult_desk.mail import valid_email

TOKEN_MAX_AGE = 180 * 24 * 3600


def _secret() -> str:
    """A real server secret. app_config's public fallback values would let anyone sign a token."""
    for name in ("SECRET_KEY", "JWT_SECRET_KEY"):
        value = current_app.config.get(name)
        if value and value not in ("fallback-secret", "change-this-in-prod"):
            return value
    raise RuntimeError("no server secret is configured")


def _signer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(_secret(), salt="ask-question-web-v1")


def create() -> str:
    """A new guest's token. The users table needs an email, so the guest gets one that can never exist."""
    signer = _signer()
    user = User(email=f"{uuid.uuid4().hex}@web-guest.invalid", provider="web_guest")
    db.session.add(user)
    db.session.commit()
    return signer.dumps(user.id)


def read_token(token: str) -> int | None:
    try:
        user_id = _signer().loads(token, max_age=TOKEN_MAX_AGE)
    except BadSignature:
        return None
    return user_id if isinstance(user_id, int) else None


def clean_contact(value) -> str | None:
    """A phone number as digits with + (10 digits = India), or an email in small letters."""
    text = str(value or "").strip().lower()
    if "@" in text:
        return text if len(text) <= 120 and valid_email(text) else None
    if not re.fullmatch(r"\+?[\d\s()-]+", text):
        return None
    digits = re.sub(r"\D", "", text)
    if not text.startswith("+"):
        digits = digits.lstrip("0")
        if len(digits) == 10:
            digits = "91" + digits if digits[0] in "6789" else ""
    return f"+{digits}" if 10 <= len(digits) <= 15 else None


def save_contact(user_id: int, contact: str) -> None:
    db.session.merge(AskBuyer(user_id=user_id, contact=contact))
    db.session.commit()
