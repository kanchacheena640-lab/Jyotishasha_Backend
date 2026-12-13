"""Lal Kitab Upay tracker entitlement API (no login; tracker progress stays on the phone).

POST /api/lal-kitab/tracker/redeem       {code}                              -> signed token (PDF claim code)
POST /api/lal-kitab/tracker/unlock-play  {purchase_token, product_id, kind} -> signed token (in-app purchase)
POST /api/lal-kitab/tracker/activate     {token}  -> starts the 50 days once (idempotent), fresh token
POST /api/lal-kitab/tracker/status       {token}  -> state, expiry, fresh token

Strict JSON bodies, rate limits before any work, Cache-Control: no-store, generic errors,
no codes/tokens/emails in logs. Fails closed (503) without LK_TOKEN_SECRET.
"""
from __future__ import annotations

import json
import logging

from flask import Blueprint, Response, request
from werkzeug.exceptions import RequestEntityTooLarge

from modules.lal_kitab import tracker_service as svc
from modules.lal_kitab import tracker_tokens as tokens
from modules.payments.google_play_identifiers import is_valid_product_id, is_valid_purchase_token
from modules.reviews import rate_limit

routes_lal_kitab_tracker = Blueprint("routes_lal_kitab_tracker", __name__)
_log = logging.getLogger("lal_kitab_tracker")

MAX_BODY_BYTES = 2048
# (bucket, limit, window seconds); "ip" buckets are per hashed client IP
LIMITS = {
    "redeem": (("ip", 10, 3600), ("ip-day", 30, 86400), ("global", 1000, 3600)),
    "unlock": (("ip", 20, 3600), ("global", 3000, 3600)),
    "token": (("ip", 120, 3600), ("global", 20000, 3600)),
}


class _Bad(Exception):
    def __init__(self, err: str, status: int = 400):
        self.err, self.status = err, status


def _respond(payload: dict, status: int = 200) -> Response:
    resp = Response(json.dumps(payload, separators=(",", ":")), status=status,
                    content_type="application/json; charset=utf-8")
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _error(err: str, status: int) -> Response:
    return _respond({"ok": False, "err": err}, status)


def _limited(group: str) -> bool:
    ip = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    for name, limit, window in LIMITS[group]:
        key = "all" if name == "global" else ip
        if not rate_limit.allow(f"lk-tracker-{group}-{name}", key, limit, window):
            return True
    return False


def _body(allowed: set, required: set) -> dict:
    if request.mimetype != "application/json":
        raise _Bad("bad_body", 415)
    if request.content_length is not None and request.content_length > MAX_BODY_BYTES:
        raise _Bad("bad_body", 413)
    request.max_content_length = MAX_BODY_BYTES
    try:
        raw = request.get_data(cache=False)
    except RequestEntityTooLarge:
        raise _Bad("bad_body", 413)
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise _Bad("bad_body")
    if not isinstance(body, dict) or set(body) - allowed or required - set(body):
        raise _Bad("bad_body")
    return body


def _handle(group: str, work):
    if _limited(group):
        return _error("rate_limited", 429)
    try:
        if not tokens.configured():
            return _error("unavailable", 503)
        return _respond(work())
    except _Bad as bad:
        return _error(bad.err, bad.status)
    except svc.TrackerError as exc:
        return _error(exc.err, exc.status)
    except tokens.TokenConfigError:
        return _error("unavailable", 503)
    except Exception as exc:  # never echo exception text
        try:
            from extensions import db
            db.session.rollback()
        except Exception:
            pass
        _log.error("lal_kitab_tracker failed: %s", type(exc).__name__)
        return _error("server", 500)


@routes_lal_kitab_tracker.route("/api/lal-kitab/tracker/redeem", methods=["POST"])
def redeem():
    def work():
        body = _body({"code"}, {"code"})
        code = tokens.normalize_code(body["code"])
        if code is None:
            raise svc.TrackerError("invalid_code", 404)
        return svc.view(svc.redeem(code))
    return _handle("redeem", work)


@routes_lal_kitab_tracker.route("/api/lal-kitab/tracker/unlock-play", methods=["POST"])
def unlock_play():
    def work():
        body = _body({"purchase_token", "product_id", "kind"}, {"purchase_token", "product_id", "kind"})
        token, product, kind = body["purchase_token"], body["product_id"], body["kind"]
        if not is_valid_purchase_token(token) or not is_valid_product_id(product) \
                or kind not in ("report", "tracker_50"):
            raise _Bad("bad_body")
        if kind == "tracker_50":
            if product != svc.tracker_product_id():
                raise _Bad("bad_body")
            return svc.view(svc.unlock_play_tracker(token, product))
        return svc.view(svc.unlock_play_report(token))
    return _handle("unlock", work)


def _token_route(action):
    def work():
        body = _body({"token"}, {"token"})
        return svc.view(action(svc.from_token(body["token"])))
    return _handle("token", work)


@routes_lal_kitab_tracker.route("/api/lal-kitab/tracker/activate", methods=["POST"])
def activate():
    return _token_route(svc.activate)


@routes_lal_kitab_tracker.route("/api/lal-kitab/tracker/status", methods=["POST"])
def status():
    return _token_route(lambda row: row)
