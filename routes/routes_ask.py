"""Ek Sawal Challenge API for the website's question page and the app.

  POST /api/ask/guest                                -> token for the header X-Ask-Token (website, no login)
  GET  /api/ask/status                               free question left? questions left in the pack?
  POST /api/ask/question       {request_id, birth, question}  starts the answer
  GET  /api/ask/answer/<request_id>                  running | done | failed
  POST /api/ask/pack/order     {contact}             phone or email -> Razorpay order for 5 questions, Rs 99 (website)
  POST /api/ask/pack/verify    {order_id, payment_id, razorpay_signature}

The app sends its normal login (Authorization: Bearer). The website's token opens only these routes.
"""
import logging
from datetime import date, datetime
from functools import wraps

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from modules.ask_question import guest, service
from modules.reviews import rate_limit
from modules.services import chat_pack_service
from modules.services.asknow_request_service import normalize_request_id
from services.birth_timezone_resolver import BirthTimezoneError, resolve_birth_utc_datetime

routes_ask = Blueprint("routes_ask", __name__)
logger = logging.getLogger("ask_question")

MAX_QUESTION = 500


def _error(code: str, status: int):
    return jsonify({"success": False, "error": code}), status


def _body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def signed_in(view):
    """Calls view(user_id, channel=...) for a valid website token or app login."""
    @wraps(view)
    def wrapper(**kwargs):
        token = request.headers.get("X-Ask-Token", "")
        if token:
            user_id, channel = guest.read_token(token), "web"
        else:
            verify_jwt_in_request(optional=True)
            identity = get_jwt_identity()
            user_id, channel = int(identity) if identity is not None else None, "app"
        if user_id is None:
            return _error("login_required", 401)
        return view(user_id, channel, **kwargs)
    return wrapper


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


@routes_ask.route("/api/ask/guest", methods=["POST"])
def ask_guest():
    caller = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    # Many phones share one address on mobile networks, so this limit is loose.
    if not rate_limit.allow("ask-guest", caller, 30, 24 * 3600):
        return _error("busy", 429)
    return jsonify({"success": True, "token": guest.create()}), 200


@routes_ask.route("/api/ask/status", methods=["GET"])
@signed_in
def ask_status(user_id, channel):
    return jsonify({"success": True, **service.status(user_id)}), 200


@routes_ask.route("/api/ask/question", methods=["POST"])
@signed_in
def ask_question(user_id, channel):
    data = _body()
    request_id = normalize_request_id(data.get("request_id"))
    question = " ".join(str(data.get("question") or "").split())[:MAX_QUESTION]
    birth = _birth(data.get("birth"))
    if birth is None:
        return _error("bad_birth", 400)
    if request_id is None or len(question) < 5:
        return _error("bad_question", 400)
    if not rate_limit.allow("ask-question", str(user_id), 20, 3600):
        return _error("busy", 429)
    try:
        state = service.start(user_id, request_id, birth, question, channel)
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
    contact = guest.clean_contact(_body().get("contact"))
    if contact is None:
        return _error("bad_contact", 400)
    if not rate_limit.allow("ask-order", str(user_id), 10, 3600):
        return _error("busy", 429)
    guest.save_contact(user_id, contact)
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
