"""Signed tracker tokens and report claim codes for the Lal Kitab Upay app.

Everything is keyed by LK_TOKEN_SECRET (>= 32 chars). Without it every caller
fails closed (TokenConfigError) -- no token is issued and no claim code exists.
Separate HMAC sub-keys are derived per purpose so a token signature can never be
reused as a claim code (or the other way round). Nothing here logs anything.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re

SECRET_ENV = "LK_TOKEN_SECRET"
MIN_SECRET_LENGTH = 32
KEY_ID = "1"
TOKEN_VERSION = 1
MAX_TOKEN_LENGTH = 512

# Unambiguous alphabet: no 0/O, 1/I/L. 31 symbols ** 10 ~ 8.2e14 codes (~49.5 bits).
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LENGTH = 10

DEFAULT_PACKAGE = "com.lalkitabupay"
PLAY_URL = "https://play.google.com/store/apps/details?id={package}&referrer=lk_claim%3D{code}"


class TokenConfigError(RuntimeError):
    """LK_TOKEN_SECRET is missing or shorter than 32 characters."""


def configured() -> bool:
    return len(os.getenv(SECRET_ENV, "")) >= MIN_SECRET_LENGTH


def _subkey(purpose: str) -> bytes:
    secret = os.getenv(SECRET_ENV, "")
    if len(secret) < MIN_SECRET_LENGTH:
        raise TokenConfigError("LK_TOKEN_SECRET is not configured")
    return hmac.new(secret.encode("utf-8"), purpose.encode("ascii"), hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ---- claim codes (printed in report PDFs) ----

def claim_code_for_order(order_id: int) -> str:
    """Deterministic per order (a re-generated PDF shows the same code), unguessable without the secret."""
    digest = hmac.new(_subkey("lk-claim-code-v1"), f"order:{int(order_id)}".encode("ascii"), hashlib.sha256).digest()
    n = int.from_bytes(digest, "big")
    chars = []
    for _ in range(CODE_LENGTH):
        n, r = divmod(n, len(CODE_ALPHABET))
        chars.append(CODE_ALPHABET[r])
    return "".join(chars)


def normalize_code(raw) -> str | None:
    """Accepts 'abcde-fghjk', spaces, lower case. None if it cannot be a valid code."""
    if not isinstance(raw, str) or len(raw) > 32:
        return None
    code = re.sub(r"[\s\-]", "", raw).upper()
    if len(code) != CODE_LENGTH or any(c not in CODE_ALPHABET for c in code):
        return None
    return code


def display_code(code: str) -> str:
    return f"{code[:5]}-{code[5:]}"


def code_hash(code: str) -> str:
    """Keyed hash, so a leaked table alone cannot be brute-forced back into codes."""
    return hmac.new(_subkey("lk-claim-hash-v1"), code.encode("ascii"), hashlib.sha256).hexdigest()


def play_package() -> str:
    return os.getenv("LK_PLAY_PACKAGE_NAME", "").strip() or DEFAULT_PACKAGE


def claim_url(code: str) -> str:
    return PLAY_URL.format(package=play_package(), code=code)


# ---- signed tokens (held by the app) ----

def sign(payload: dict) -> str:
    body = _b64(json.dumps({**payload, "v": TOKEN_VERSION, "kid": KEY_ID},
                           separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = _b64(hmac.new(_subkey("lk-token-v1"), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(token) -> dict | None:
    """Payload dict if the signature is ours, else None. Raises TokenConfigError without a secret."""
    key = _subkey("lk-token-v1")
    if not isinstance(token, str) or len(token) > MAX_TOKEN_LENGTH or token.count(".") != 1:
        return None
    body, sig = token.split(".")
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", body or "") or not re.fullmatch(r"[A-Za-z0-9_\-]+", sig or ""):
        return None
    expected = _b64(hmac.new(key, body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        payload = json.loads(_unb64(body))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("v") != TOKEN_VERSION or payload.get("kid") != KEY_ID \
            or not isinstance(payload.get("ref"), str):
        return None
    return payload
