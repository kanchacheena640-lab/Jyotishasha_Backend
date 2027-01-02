"""The Jyotishasha Astrologer app: plan check and AI help. No login and no personal data: a client's name, phone,
birth date and place never come here. Questions are not stored or logged."""

import logging
import os

from flask import Blueprint, jsonify, request

from email_utils import send_text_email, smtp_settings
from modules.astrologer import ask, plans
from modules.astrologer.facts import FactsError
from modules.reviews import rate_limit
from modules.services.asknow_request_service import normalize_request_id

logger = logging.getLogger("astrologer")
routes_astrologer = Blueprint("routes_astrologer", __name__, url_prefix="/api/astrologer")


def _answer(work, bucket: str, limit: int):
    key = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    if not rate_limit.allow(bucket, key, limit, 60):
        return jsonify({"ok": False, "error": "too_many"}), 429
    body = request.get_json(silent=True) if request.method == "POST" else {}
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "send a JSON object"}), 400
    try:
        return jsonify({"ok": True, **work(body, (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip())})
    except plans.PlanError as exc:
        return jsonify({"ok": False, "error": exc.code}), exc.status
    except FactsError as exc:
        return jsonify({"ok": False, "error": "facts", "field": str(exc)}), 400


@routes_astrologer.post("/session")
def session():
    def work(body, _):
        token = body.get("purchase_token")
        if not isinstance(token, str) or not 0 < len(token) <= 2000:
            raise plans.PlanError("purchase_invalid", 400)
        return plans.session(token)
    return _answer(work, "astrologer-session", 20)


@routes_astrologer.post("/ask")
def ask_start():
    def work(body, token):
        question = body.get("question")
        question = " ".join(question.split()) if isinstance(question, str) else ""
        if not 3 <= len(question) <= ask.MAX_QUESTION:
            raise plans.PlanError("question_length", 400)
        request_id = normalize_request_id(body.get("request_id"))
        if not request_id:
            raise plans.PlanError("request_id", 400)
        language = "en" if body.get("language") == "en" else "hi"
        return ask.start(plans.find(token), request_id, body.get("facts"), question, language)
    return _answer(work, "astrologer-ask", 10)


@routes_astrologer.get("/ask/<request_id>")
def ask_read(request_id):
    return _answer(lambda _, token: ask.read(plans.find(token), request_id), "astrologer-poll", 120)


@routes_astrologer.post("/flag")
def flag():
    """"Report this answer" (Google Play asks for it). What the astrologer sends goes to the owner's inbox only."""
    def work(body, token):
        plans.find(token)
        answer = str(body.get("answer") or "").strip()[:4000]
        if not answer:
            raise plans.PlanError("answer", 400)
        try:
            mail = smtp_settings()
            send_text_email(os.getenv("ASTROLOGER_REPORTS_EMAIL") or mail["reply_to"] or mail["sender_email"],
                            "Astrologer app: an AI answer was reported", f"The answer:\n{answer}")
        except Exception as exc:
            logger.error("astrologer report email failed: %s", type(exc).__name__)
            raise plans.PlanError("try_later", 503)
        return {}
    return _answer(work, "astrologer-flag", 3)
