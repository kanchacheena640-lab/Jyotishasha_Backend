"""Calls to Meta. Environment variables (all set in Render, never in git):

    COMMENT_DM_ENABLED       "true" to send; anything else = comments are ignored
    COMMENT_DM_VERIFY_TOKEN  any long random text, typed again in Meta's webhook form
    COMMENT_DM_APP_SECRET    the Meta app's secret; signs the webhooks of both platforms
    COMMENT_DM_IG_USER_ID, COMMENT_DM_IG_TOKEN
    COMMENT_DM_FB_PAGE_ID, COMMENT_DM_FB_TOKEN

Instagram uses Meta's "Unified login" (new apps cannot use "Instagram login" any
more), so both platforms are called on graph.facebook.com. Each works on its own,
so Instagram can be live before Facebook.
Tokens are sent in a header and never logged.
"""
from __future__ import annotations

import hashlib
import hmac
import os

import requests

API = "https://graph.facebook.com/v25.0"
TIMEOUT = 10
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


def _token(platform: str) -> str:
    return _env(_PREFIX[platform] + "TOKEN")


def configured(platform: str) -> bool:
    return bool(account_id(platform) and _token(platform) and _env("COMMENT_DM_APP_SECRET"))


def verify_token_ok(provided: str | None) -> bool:
    expected = _env("COMMENT_DM_VERIFY_TOKEN")
    return bool(expected and provided) and hmac.compare_digest(provided.encode(), expected.encode())


def signature_ok(raw_body: bytes, header: str | None) -> bool:
    """Meta signs the exact bytes it sent with the app secret."""
    secret = _env("COMMENT_DM_APP_SECRET")
    if not secret or not header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.encode())


def _call(method: str, platform: str, path: str, **kwargs) -> dict:
    try:
        res = requests.request(method, f"{API}/{path}", headers={"Authorization": f"Bearer {_token(platform)}"},
                               timeout=TIMEOUT, **kwargs)
    except requests.RequestException as exc:
        raise MetaError(f"network: {type(exc).__name__}", retry=True) from None
    try:
        body = res.json()
    except ValueError:
        body = {}
    if res.ok:
        return body
    err = body.get("error") or {}
    detail = f"{res.status_code} code={err.get('code')} sub={err.get('error_subcode')} {err.get('message') or ''}"
    raise MetaError(detail.strip()[:300], retry=res.status_code >= 500 or res.status_code == 429
                    or bool(err.get("is_transient")))


def send_private_reply(platform: str, comment_id: str, text: str) -> None:
    _call("POST", platform, f"{account_id(platform)}/messages",
          json={"recipient": {"comment_id": comment_id}, "message": {"text": text}})


def subscribe(platform: str) -> None:
    """Ask Meta to send this account's comments to our webhook. Safe to repeat."""
    _call("POST", platform, f"{account_id(platform)}/subscribed_apps",
          json={"subscribed_fields": "comments" if platform == "instagram" else "feed"})


def instagram_accounts() -> list[dict]:
    """[{id, username}] the Instagram token can use: where COMMENT_DM_IG_USER_ID comes from."""
    if not _token("instagram"):
        return []
    return _call("GET", "instagram", "me/assigned_instagram_accounts", params={"fields": "id,username"}).get("data") or []
