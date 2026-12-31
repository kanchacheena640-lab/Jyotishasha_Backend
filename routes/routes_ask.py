"""Ek Sawal Challenge API for the website's question page and the app.

  POST /api/ask/code           {email, language}     send the 6-digit code (website)
  POST /api/ask/login          {email, code}         -> token for the header X-Ask-Token (website)
  POST /api/ask/google         {credential}          -> the same token, for a Google sign-in (website)
  POST /api/ask/streak         {day, shared}         the app showed today's horoscope or Panchang, or shared a card
  POST /api/ask/verdict        {matched}             did the app's free answer match? "no" opens one more try
  GET  /api/ask/status                               free question left? questions left in the pack?
  POST /api/ask/question       {request_id, birth, question, retry, history}  starts the answer
  GET  /api/ask/answer/<request_id>                  running | done | failed
  POST /api/ask/pack/order                           Razorpay order for 5 questions, Rs 99 (website)
  POST /api/ask/pack/verify    {order_id, payment_id, razorpay_signature}
  POST /api/ask/track          {visit, step, detail, source, language}  one step of a visit (website, no sign-in)
  GET  /admin/api/ask-challenge?from=YYYY-MM-DD&to=YYYY-MM-DD           the numbers for the owner's page

The app sends its normal login (Authorization: Bearer). The website's token opens only these routes.
"""
import logging
import os
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from modules.ask_question import free_once, funnel, service, streak, web_login
from modules.consult_desk.mail import valid_email
from modules.reviews import rate_limit
from modules.services import chat_pack_service
from modules.services.asknow_request_service import normalize_request_id
from routes.routes_app_version import admin_or_bridge_required
from services.birth_timezone_resolver import BirthTimezoneError, resolve_birth_utc_datetime

routes_ask = Blueprint("routes_ask", __name__)
logger = logging.getLogger("ask_question")

MAX_QUESTION = 500
HISTORY_TURNS, MAX_HISTORY_ANSWER = 3, 900
DAY = 24 * 3600


def _error(code: str, status: int):
    return jsonify({"success": False, "error": code}), status


def _body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _limit(name: str, default: int) -> int:
    try:
        return int(os.getenv(name) or default)
    except ValueError:
        return default


def signed_in(view):
    """Calls view(user_id, channel=...) for a valid website token or app login."""
    @wraps(view)
    def wrapper(**kwargs):
        token = request.headers.get("X-Ask-Token", "")
        if token:
            user_id, channel = web_login.read_token(token), "web"
        else:
            verify_jwt_in_request(optional=True)
            identity = get_jwt_identity()
            user_id, channel = int(identity) if identity is not None else None, "app"
        if user_id is None:
            return _error("login_required", 401)
        return view(user_id, channel, **kwargs)
    return wrapper


def _email(data: dict):
    email = str(data.get("email") or "").strip().lower()
    return email if len(email) <= 120 and valid_email(email) else None


def _birth(value) -> dict | None:
    value = value if isinstance(value, dict) else {}
    dob, tob = str(value.get("dob") or "").strip(), str(value.get("tob") or "").strip()
    try:
        lat, lng = float(value["lat"]), float(value["lng"])
        # Old app profiles may hold DD-MM-YYYY or a time with AM/PM.
        day = datetime.strptime(dob, "%d-%m-%Y" if dob[2:3] == "-" else "%Y-%m-%d").date()
        clock = datetime.strptime(tob.upper(), "%I:%M %p") if tob[-1:] in "mM" else datetime.strptime(tob[:5], "%H:%M")
        dob, tob = day.isoformat(), clock.strftime("%H:%M")
        if not date(1900, 1, 1) <= day <= date.today() or (lat == 0 and lng == 0):
            return None
        resolve_birth_utc_datetime(dob, tob, lat, lng)
    except (KeyError, TypeError, ValueError, BirthTimezoneError):
        return None
    return {"dob": dob, "tob": tob, "lat": lat, "lng": lng}


@routes_ask.route("/api/ask/code", methods=["POST"])
def ask_code():
    data = _body()
    email = _email(data)
    if email is None:
        return _error("bad_email", 400)
    caller = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    # Many phones share one address on mobile networks, so that limit is loose.
    if not (rate_limit.allow("ask-code-email", web_login._key(email)[-24:], 4, 3600)
            and rate_limit.allow("ask-code-caller", caller, 30, 3600)):
        return _error("too_many_codes", 429)
    # The mail account also sends the paid reports, so the codes never use up its daily allowance.
    if not rate_limit.allow("ask-code-all", "day", _limit("ASK_CODE_DAILY_LIMIT", 250), DAY):
        logger.error("ask question: daily limit of email codes reached")
        return _error("busy", 503)
    try:
        web_login.send_code(email, data.get("language") or "hi")
    except Exception as exc:
        logger.error("ask question: code email failed: %s", type(exc).__name__)
        return _error("email_failed", 502)
    return jsonify({"success": True}), 200


@routes_ask.route("/api/ask/login", methods=["POST"])
def ask_login():
    data = _body()
    email, code = _email(data), "".join(ch for ch in str(data.get("code") or "") if ch.isdigit())
    if email is None or len(code) != 6 or not web_login.check_code(email, code):
        return _error("bad_code", 400)
    user_id = web_login.user_for(email)
    return jsonify({"success": True, "token": web_login.make_token(user_id), **service.status(user_id)}), 200


@routes_ask.route("/api/ask/google", methods=["POST"])
def ask_google():
    email = web_login.google_email(_body().get("credential"))
    if email is None:
        return _error("google_failed", 400)
    user_id = web_login.user_for(email)
    return jsonify({"success": True, "token": web_login.make_token(user_id), **service.status(user_id)}), 200


def _status(user_id: int, day) -> dict:
    return {"success": True, **service.status(user_id), "streak": streak.status(user_id, streak.user_day(day))}


@routes_ask.route("/api/ask/status", methods=["GET"])
@signed_in
def ask_status(user_id, channel):
    return jsonify(_status(user_id, request.args.get("day"))), 200


@routes_ask.route("/api/ask/streak", methods=["POST"])
@signed_in
def ask_streak(user_id, channel):
    data = _body()
    day = data.get("day")
    if channel == "app":  # the streak is the app's
        streak.mark(user_id, streak.user_day(day), shared=data.get("shared") is True)
    return jsonify(_status(user_id, day)), 200


@routes_ask.route("/api/ask/verdict", methods=["POST"])
@signed_in
def ask_verdict(user_id, channel):
    matched = _body().get("matched")
    if channel != "app" or not isinstance(matched, bool):
        return _error("bad_verdict", 400)
    free_once.set_verdict(user_id, matched)
    return jsonify({"success": True, **service.status(user_id)}), 200


def _history(raw) -> list:
    """The open chat, sent along by the app with every question. It is used for this one answer and never stored."""
    rows = [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []
    out = [{"question": " ".join(str(r.get("question") or "").split())[:MAX_QUESTION],
            "answer": " ".join(str(r.get("answer") or "").split())[:MAX_HISTORY_ANSWER]} for r in rows[-HISTORY_TURNS:]]
    return [r for r in out if r["question"] and r["answer"]]


@routes_ask.route("/api/ask/question", methods=["POST"])
@signed_in
def ask_question(user_id, channel):
    data = _body()
    request_id = normalize_request_id(data.get("request_id"))
    question = " ".join(str(data.get("question") or "").split())[:MAX_QUESTION]
    birth = _birth(data.get("birth"))
    if birth is None:
        return _error("bad_birth", 400)
    history = _history(data.get("history")) if channel == "app" else []
    if request_id is None or len(question) < (2 if history else 5):  # "Kab?" is enough inside a chat
        return _error("bad_question", 400)
    if not rate_limit.allow("ask-question", str(user_id), 20, 3600):
        return _error("busy", 429)
    try:
        state = service.start(user_id, request_id, birth, question, channel, retry=data.get("retry") is True,
                              history=history)
    except service.AskError as exc:
        return _error(exc.code, exc.status)
    return jsonify({"success": True, "status": state}), 202


@routes_ask.route("/api/ask/answer/<request_id>", methods=["GET"])
@signed_in
def ask_answer(user_id, channel, request_id):
    out = service.read(user_id, request_id)
    if out["status"] == "done":
        out.update(service.status(user_id))
    response = jsonify({"success": True, **out})
    response.headers["Cache-Control"] = "no-store"
    return response, 200


@routes_ask.route("/api/ask/pack/order", methods=["POST"])
@signed_in
def ask_pack_order(user_id, channel):
    if not rate_limit.allow("ask-order", str(user_id), 10, 3600):
        return _error("busy", 429)
    pack = chat_pack_service.create_chatpack_order(
        user_id, chat_pack_service.CHALLENGE_PACK_AMOUNT, chat_pack_service.CHALLENGE_PACK_QUESTIONS)
    return jsonify({"success": True, "order_id": pack["razorpay_order_id"], "amount": pack["amount"] * 100,
                    "currency": "INR", "questions": pack["questions_total"]}), 200


@routes_ask.route("/api/ask/pack/verify", methods=["POST"])
@signed_in
def ask_pack_verify(user_id, channel):
    data = _body()
    ids = [data.get(k) for k in ("order_id", "payment_id", "razorpay_signature")]
    if not all(isinstance(v, str) and v for v in ids):
        return _error("missing_fields", 400)
    try:
        chat_pack_service.verify_chatpack_payment(*ids, user_id)
    except ValueError:
        return _error("payment_not_verified", 400)
    return jsonify({"success": True, **service.status(user_id)}), 200


@routes_ask.route("/api/ask/track", methods=["POST"])
def ask_track():
    caller = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    # Loose, because many phones share one address on mobile networks.
    if not rate_limit.allow("ask-track", caller, 600, 3600):
        return _error("busy", 429)
    return ("", 204) if funnel.record(_body()) else _error("bad_step", 400)


@routes_ask.route("/admin/api/ask-challenge", methods=["GET"])
@admin_or_bridge_required
def ask_challenge_numbers():
    today = (datetime.utcnow() + funnel.IST).date()
    try:
        last = date.fromisoformat(request.args.get("to") or today.isoformat())
        first = date.fromisoformat(request.args.get("from") or (last - timedelta(days=6)).isoformat())
    except ValueError:
        return _error("bad_dates", 400)
    if not 0 <= (last - first).days <= 366:
        return _error("bad_dates", 400)
    return jsonify({"from": first.isoformat(), "to": last.isoformat(), **funnel.stats(first, last)}), 200
