"""The website asks for a Google sign-in. Where Google does not work (the Instagram and Facebook browsers block it),
a 6-digit code sent to the email proves who is asking. Both lead to the same account as the app's login.

The token it gives opens only the question page's own API (routes/routes_ask.py), never the app account.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time

from flask import current_app
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from email_utils import send_text_email
from extensions import db
from modules.auth.models import User
from modules.reviews import rate_limit

CODE_MINUTES = 10
MAX_TRIES = 5
TOKEN_MAX_AGE = 180 * 24 * 3600
# The web client of the app's own Firebase project. It is public: every page with a Google button shows its own.
GOOGLE_CLIENT_ID = "657916208451-vf5res744jglt8r8bheubc5a41scsd9l.apps.googleusercontent.com"
logger = logging.getLogger("ask_question")
_memory: dict = {}
_lock = threading.Lock()

MAIL = {
    "hi": ("{code} आपका ज्योतिष आशा कोड है",
           "नमस्ते,\n\nअपना सवाल पूछने के लिए यह कोड डालें: {code}\n\nयह कोड {minutes} मिनट तक चलेगा। अगर आपने कोड नहीं माँगा था, "
           "तो इस ईमेल पर ध्यान न दें।\n\nज्योतिष आशा"),
    "en": ("{code} is your Jyotishasha code",
           "Hello,\n\nEnter this code to ask your question: {code}\n\nIt works for {minutes} minutes. If you did not ask for a "
           "code, ignore this email.\n\nJyotishasha"),
}


def _secret() -> str:
    """A real server secret. app_config's public fallback values would let anyone sign a token."""
    for name in ("SECRET_KEY", "JWT_SECRET_KEY"):
        value = current_app.config.get(name)
        if value and value not in ("fallback-secret", "change-this-in-prod"):
            return value
    raise RuntimeError("no server secret is configured")


def _key(email: str) -> str:
    return "ask-code:" + hashlib.sha256(email.encode("utf-8")).hexdigest()


def _hash(email: str, code: str) -> str:
    return hmac.new(_secret().encode("utf-8"), f"{email}:{code}".encode("utf-8"),
                    hashlib.sha256).hexdigest()


def _save(key: str, value: dict | None, seconds: int = CODE_MINUTES * 60) -> None:
    redis = rate_limit._redis()
    if redis is not None:
        try:
            redis.setex(key, seconds, json.dumps(value)) if value else redis.delete(key)
            return
        except Exception:
            pass
    with _lock:
        for k in [k for k, (_, exp) in _memory.items() if exp < time.time()]:
            del _memory[k]
        if value:
            _memory[key] = (value, time.time() + seconds)
        else:
            _memory.pop(key, None)


def _load(key: str) -> dict | None:
    redis = rate_limit._redis()
    if redis is not None:
        try:
            raw = redis.get(key)
            if raw:
                return json.loads(raw)
        except Exception:
            pass
    with _lock:
        value, expires = _memory.get(key, (None, 0))
    return value if expires > time.time() else None


def send_code(email: str, language: str) -> None:
    """Raises on a mail failure, so the page never says that an unsent code was sent."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    subject, body = MAIL["en" if language == "en" else "hi"]
    send_text_email(email, subject.format(code=code), body.format(code=code, minutes=CODE_MINUTES))
    _save(_key(email), {"hash": _hash(email, code)})


def check_code(email: str, code: str) -> bool:
    """A code works once. Five wrong tries end it."""
    saved = _load(_key(email))
    if not saved or not rate_limit.allow("ask-code-try", saved["hash"][:24], MAX_TRIES, 3600):
        return False
    if not hmac.compare_digest(saved["hash"], _hash(email, code)):
        return False
    _save(_key(email), None)
    return True


def google_email(credential) -> str | None:
    """The email that Google has proven for this sign-in, made for our own site and still valid."""
    if not isinstance(credential, str) or len(credential) > 5000:
        return None
    try:
        claims = id_token.verify_oauth2_token(credential, google_requests.Request(),
                                              os.getenv("GOOGLE_WEB_CLIENT_ID") or GOOGLE_CLIENT_ID)
    except Exception as exc:
        logger.warning("ask question: google sign-in refused: %s", type(exc).__name__)
        return None
    email = claims.get("email")
    return email.strip().lower() if claims.get("email_verified") is True and email else None


def user_for(email: str) -> int:
    """The account of this (just proven) email: the app's own if there is one, otherwise a new one."""
    from routes.routes_auth import _quarantine_unverified_password_account

    user = User.query.filter(func.lower(User.email) == email).order_by(User.id).first()
    if user is not None and user.password_hash and not user.firebase_uid:
        # Nobody ever proved that this old password account owns the email (same rule as the app's sign-in).
        _quarantine_unverified_password_account(user)
        user = None
    if user is None:
        user = User(email=email, provider="web")
        db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # the same person confirmed twice at the same moment
        db.session.rollback()
        user = User.query.filter(func.lower(User.email) == email).first()
    return user.id


def _signer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(_secret(), salt="ask-question-web-v1")


def make_token(user_id: int) -> str:
    return _signer().dumps(user_id)


def read_token(token: str) -> int | None:
    try:
        user_id = _signer().loads(token, max_age=TOKEN_MAX_AGE)
    except BadSignature:
        return None
    return user_id if isinstance(user_id, int) else None
