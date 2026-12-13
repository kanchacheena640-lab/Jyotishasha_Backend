"""POST /api/lal-kitab/chart: one-call Lal Kitab chart for the Lal Kitab Upay app.

No login. Strict validation, per-IP and global rate limits, no birth data in logs/DB,
Cache-Control: no-store on every response. Error text from exceptions is never returned.
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import date, datetime

import pytz
from flask import Blueprint, Response, request
from werkzeug.exceptions import RequestEntityTooLarge

from modules.lal_kitab import chart_service
from modules.payments.lal_kitab_evidence import LalKitabEvidenceError
from modules.reviews import rate_limit
from services.birth_timezone_resolver import BirthTimezoneError

routes_lal_kitab = Blueprint("routes_lal_kitab", __name__)
_log = logging.getLogger("lal_kitab_chart")

MAX_BODY_BYTES = 1024
MIN_DOB = date(1900, 1, 1)
ALLOWED_KEYS = {"dob", "tob", "lat", "lng", "lang"}
IP_LIMIT = (30, 60)            # requests, seconds
GLOBAL_LIMIT = (3000, 3600)
_DOB_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TOB_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_IST = pytz.timezone("Asia/Kolkata")


class _Bad(Exception):
    def __init__(self, err: str, status: int = 400):
        self.err, self.status = err, status


def _respond(payload: dict, status: int = 200) -> Response:
    resp = Response(json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                    status=status, content_type="application/json; charset=utf-8")
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _error(err: str, status: int) -> Response:
    return _respond({"ok": False, "err": err}, status)


def _number(value, lo: float, hi: float, err: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or not lo <= value <= hi:
        raise _Bad(err)
    return float(value)


def _parse(body: dict):
    if not isinstance(body, dict) or set(body) - ALLOWED_KEYS:
        raise _Bad("bad_body")
    dob = body.get("dob")
    if not isinstance(dob, str) or not _DOB_RE.match(dob):
        raise _Bad("bad_dob")
    try:
        dob_date = datetime.strptime(dob, "%Y-%m-%d").date()
    except ValueError:
        raise _Bad("bad_dob")
    if not MIN_DOB <= dob_date <= datetime.now(_IST).date():
        raise _Bad("bad_dob")
    tob = body.get("tob")
    if tob is not None and (not isinstance(tob, str) or not _TOB_RE.match(tob)):
        raise _Bad("bad_tob")
    if "lat" not in body or "lng" not in body:
        raise _Bad("bad_coords")
    lat = _number(body["lat"], -90, 90, "bad_coords")
    lng = _number(body["lng"], -180, 180, "bad_coords")
    lang = body.get("lang", "hi")
    if lang not in ("hi", "en"):
        raise _Bad("bad_lang")
    return dob, tob, lat, lng, lang


def _rate_limited() -> bool:
    key = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    return not (rate_limit.allow("lk-chart-ip", key, *IP_LIMIT)
                and rate_limit.allow("lk-chart-global", "all", *GLOBAL_LIMIT))


@routes_lal_kitab.route("/api/lal-kitab/chart", methods=["POST"])
def lal_kitab_chart():
    if _rate_limited():
        return _error("rate_limited", 429)
    try:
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
        dob, tob, lat, lng, lang = _parse(body)
        return _respond(chart_service.build_lk_chart(dob, tob, lat, lng, lang))
    except _Bad as bad:
        return _error(bad.err, bad.status)
    except BirthTimezoneError:
        return _error("tz_unresolved", 422)
    except LalKitabEvidenceError:
        _log.error("lal_kitab_chart evidence_error")
        return _error("server", 500)
    except Exception as exc:  # never echo exception text: it can contain birth data
        _log.error("lal_kitab_chart failed: %s", type(exc).__name__)
        return _error("server", 500)
