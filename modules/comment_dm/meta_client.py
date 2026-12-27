"""Calls to Meta. Environment variables (all set in Render, never in git):

    COMMENT_DM_ENABLED       "true" to send; anything else = comments are ignored
    COMMENT_DM_VERIFY_TOKEN  any long random text, typed again in Meta's webhook form
    COMMENT_DM_IG_USER_ID, COMMENT_DM_IG_TOKEN, COMMENT_DM_IG_APP_SECRET
    COMMENT_DM_FB_PAGE_ID, COMMENT_DM_FB_TOKEN, COMMENT_DM_FB_APP_SECRET

Each platform works on its own, so Instagram can be live before Facebook.
Tokens are sent in a header and never logged.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
from datetime import datetime, timedelta

import requests
from cryptography.fernet import Fernet, InvalidToken

from extensions import db
from modules.comment_dm.models import CommentDmToken

_logger = logging.getLogger(__name__)

API_VERSION = "v25.0"
TIMEOUT = 10
REFRESH_AFTER = timedelta(days=7)
HOSTS = {"instagram": "https://graph.instagram.com", "facebook": "https://graph.facebook.com"}
_PREFIX = {"instagram": "COMMENT_DM_IG_", "facebook": "COMMENT_DM_FB_"}


class MetaError(Exception):
    def __init__(self, message: str, retry: bool):
        super().__init__(message)
        self.retry = retry


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def enabled() -> bool:
    return _env("COMMENT_DM_ENABLED").lower() == "true"


def account_id(platform: str) -> str:
    return _env("COMMENT_DM_IG_USER_ID" if platform == "instagram" else "COMMENT_DM_FB_PAGE_ID")


def configured(platform: str) -> bool:
    return bool(account_id(platform) and _env(_PREFIX[platform] + "TOKEN") and _env(_PREFIX[platform] + "APP_SECRET"))


def verify_token_ok(provided: str | None) -> bool:
    expected = _env("COMMENT_DM_VERIFY_TOKEN")
    return bool(expected and provided) and hmac.compare_digest(provided.encode(), expected.encode())


def signature_ok(raw_body: bytes, header: str | None) -> bool:
    """Meta signs the exact bytes it sent, with the Instagram or the main app secret."""
    if not header or not header.startswith("sha256="):
        return False
    given = header[7:].encode()
    ok = False
    for prefix in _PREFIX.values():
        secret = _env(prefix + "APP_SECRET")
        if secret:
            ok |= hmac.compare_digest(hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest().encode(), given)
    return ok


def _cipher() -> Fernet:
    secret = _env("COMMENT_DM_IG_APP_SECRET")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"comment-dm:" + secret.encode()).digest()))


def _current_token(platform: str) -> tuple[str, CommentDmToken | None]:
    env_token = _env(_PREFIX[platform] + "TOKEN")
    if platform != "instagram":
        return env_token, None
    row = CommentDmToken.query.filter_by(platform=platform).first()
    if row and row.source_hash == hashlib.sha256(env_token.encode()).hexdigest():
        try:
            return _cipher().decrypt(row.token_encrypted.encode()).decode(), row
        except InvalidToken:
            pass
    return env_token, None


def refresh_instagram_token() -> None:
    """Renew once a week. A failure is only logged: the current token still has weeks left."""
    if not configured("instagram"):
        return
    token, row = _current_token("instagram")
    if row and datetime.utcnow() - row.refreshed_at < REFRESH_AFTER:
        return
    try:
        res = requests.get(f"{HOSTS['instagram']}/refresh_access_token",
                           params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=TIMEOUT)
        new_token = res.json().get("access_token") if res.ok else None
    except (requests.RequestException, ValueError):
        new_token = None
    if not new_token:
        # Meta refuses to renew a token younger than 24 hours, so this is normal on day one.
        _logger.warning("[comment-dm] Instagram token was not renewed")
        return
    row = CommentDmToken.query.filter_by(platform="instagram").first() or CommentDmToken(platform="instagram")
    row.token_encrypted = _cipher().encrypt(new_token.encode()).decode()
    row.source_hash = hashlib.sha256(_env("COMMENT_DM_IG_TOKEN").encode()).hexdigest()
    row.refreshed_at = datetime.utcnow()
    db.session.add(row)
    db.session.commit()


def _post(platform: str, path: str, body: dict) -> None:
    token, _ = _current_token(platform)
    try:
        res = requests.post(f"{HOSTS[platform]}/{API_VERSION}/{account_id(platform)}/{path}",
                            headers={"Authorization": f"Bearer {token}"}, json=body, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise MetaError(f"network: {type(exc).__name__}", retry=True) from None
    if res.ok:
        return
    try:
        err = res.json().get("error") or {}
    except ValueError:
        err = {}
    detail = f"{res.status_code} code={err.get('code')} sub={err.get('error_subcode')} {err.get('message') or ''}"
    raise MetaError(detail.strip()[:300], retry=res.status_code >= 500 or res.status_code == 429
                    or bool(err.get("is_transient")))


def send_private_reply(platform: str, comment_id: str, text: str) -> None:
    _post(platform, "messages", {"recipient": {"comment_id": comment_id}, "message": {"text": text}})


def subscribe(platform: str) -> None:
    """Ask Meta to send this account's comments to our webhook. Safe to repeat."""
    _post(platform, "subscribed_apps", {"subscribed_fields": "comments" if platform == "instagram" else "feed"})
