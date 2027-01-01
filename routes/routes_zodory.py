"""Everything the Zodory app and its web pages ask for. No login. Birth details, names and questions that are sent
here are never stored or logged."""

import logging
import os
from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from email_utils import send_text_email, smtp_settings
from modules.reviews import rate_limit
from modules.services.asknow_request_service import normalize_request_id
from modules.zodory import counts, prashna, reading, reports, wallet
from modules.zodory.chart import WesternInputError, birth_chart, match, old_enough, parse_date, season
from routes.routes_app_version import admin_or_bridge_required

logger = logging.getLogger("zodory")
routes_zodory = Blueprint("routes_zodory", __name__, url_prefix="/api/zodory")
PER_MINUTE = 40
MIN_AGE = 13  # below that the law asks for a parent's consent (COPPA), and OpenAI takes no data


def _person(raw):
    if not isinstance(raw, dict) or not raw.get("dob"):
        raise WesternInputError("dob is required (YYYY-MM-DD)")
    person = {"dob": raw["dob"], "tob": raw.get("tob") or None}
    if person["tob"] is not None and not isinstance(person["tob"], str):
        raise WesternInputError("tob must be HH:MM")
    if parse_date(raw["dob"]) > date.today() + timedelta(days=1):
        raise WesternInputError("dob is in the future")
    for key, name, limit in (("lat", "latitude", 90), ("lon", "longitude", 180)):
        value = raw.get(name)
        if value is None:
            person[key] = None
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) <= limit:
            raise WesternInputError(f"{name} must be a number within {limit}")
        person[key] = float(value)
    return person


def _reader(raw, on):
    """The one who uses the app, not somebody they match with."""
    person = _person(raw)
    if not old_enough(person, MIN_AGE, on):
        raise WesternInputError(f"Zodory is for people {MIN_AGE} and over.")
    return person


def _day(body):
    """The reader's own date; a phone can be at most a day off the server's."""
    on = parse_date(body.get("date") or date.today().isoformat(), "date")
    offset = body.get("utc_offset") or 0
    if isinstance(offset, bool) or not isinstance(offset, int) or not -720 <= offset <= 840:
        raise WesternInputError("utc_offset must be minutes between -720 and 840")
    return on, offset


def _today(body):
    on, _ = _day(body)
    if abs((on - date.today()).days) > 1:
        raise WesternInputError("date is not today")
    return on


def _answer(work):
    key = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    if not rate_limit.allow("zodory", key, PER_MINUTE, 60):
        return jsonify({"ok": False, "error": "Too many requests. Please try again in a minute."}), 429
    try:
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise WesternInputError("send a JSON object")
        return jsonify({"ok": True, **work(body)})
    except WesternInputError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@routes_zodory.post("/me")
def me():
    """Everything the app's first pages show, in one call."""
    def work(body):
        on, offset = _day(body)
        person = _reader(body, on)
        grown = old_enough(person, 18, on)
        chart = birth_chart(**person)
        life = season(on=on.isoformat(), **person)
        return {"chart": chart, "big_three": reading.big_three(chart), "year": reading.year(life),
                "saturn_returns": life["saturn_returns"], "transits": life["transits"],
                "today": reading.today(chart, on, offset),
                "week": [{"date": (on + timedelta(days=i)).isoformat(),
                          "title": reading.today(chart, on + timedelta(days=i), offset)["title"]} for i in range(1, 8)],
                "chips": prashna.chips(on, grown), "challenge": list(prashna.CHALLENGE),
                "reports": [r for r in reports.on_sale() if grown or r not in reports.FOR_ADULTS]}
    return _answer(work)


@routes_zodory.post("/match")
def zodory_match():
    return _answer(lambda b: {"match": reading.match_reading(match(_person(b.get("first")), _person(b.get("second"))))})


# ---- wallet, Prashna and reports ----

def _wallet_answer(work, bucket="zodory-wallet", limit=60):
    """Like _answer, for calls that belong to a phone's wallet code (Authorization: Bearer CODE)."""
    key = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
    if not rate_limit.allow(bucket, key, limit, 60):
        return jsonify({"ok": False, "error": "too_many"}), 429
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "send a JSON object"}), 400
    try:
        return jsonify({"ok": True, **work(body, (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip())})
    except wallet.WalletError as exc:
        return jsonify({"ok": False, "error": exc.code}), exc.status
    except WesternInputError as exc:
        return jsonify({"ok": False, "error": "birth", "message": str(exc)}), 400


@routes_zodory.post("/wallet")
def wallet_new():
    """A new anonymous wallet. The code is shown only here; the phone keeps it."""
    def work(body, code):
        row, code = wallet.create()
        return {"code": code, "wallet": wallet.view(row)}
    return _wallet_answer(work, "zodory-new", 6)


@routes_zodory.get("/wallet")
def wallet_read():
    def work(body, code):
        wallet.check_refunds_sometimes()
        prashna.empty_old_answers()
        return {"wallet": wallet.view(wallet.find(code))}
    return _wallet_answer(work)


@routes_zodory.delete("/wallet")
def wallet_delete():
    def work(body, code):
        wallet.delete(wallet.find(code))
        return {}
    return _wallet_answer(work)


@routes_zodory.post("/wallet/restore")
def wallet_restore():
    return _wallet_answer(lambda body, own: {"wallet": wallet.view(wallet.restore(body.get("code"), own))}, "zodory-restore", 6)


@routes_zodory.post("/purchase")
def purchase():
    def work(body, code):
        product, token = body.get("product"), body.get("token")
        if not isinstance(product, str) or not isinstance(token, str) or not token:
            raise wallet.WalletError("purchase_invalid", 400)
        return {"wallet": wallet.view(wallet.redeem(code, product, token))}
    return _wallet_answer(work, "zodory-buy", 20)


@routes_zodory.post("/ask")
def ask():
    def work(body, code):
        question = body.get("question")
        question = " ".join(question.split()) if isinstance(question, str) else ""
        if not 5 <= len(question) <= prashna.MAX_QUESTION:
            raise wallet.WalletError("question_length", 400)
        request_id = normalize_request_id(body.get("request_id"))
        if not request_id:
            raise wallet.WalletError("request_id", 400)
        client = rate_limit.client_key(request.remote_addr, request.headers.get("X-Forwarded-For"))
        on = _today(body)
        return prashna.start(wallet.find(code), request_id, _reader(body, on), question, on, body.get("country"), client)
    return _wallet_answer(work, "zodory-ask", 10)


@routes_zodory.get("/ask/<request_id>")
def ask_read(request_id):
    def work(body, code):
        row = wallet.find(code)
        return {**prashna.read(row, request_id), "wallet": wallet.view(row)}
    return _wallet_answer(work, "zodory-poll", 120)


@routes_zodory.post("/streak")
def streak():
    """The small thing of the day is done."""
    def work(body, code):
        out = wallet.mark_day(code, _today(body))
        counts.add("streak_earned" if out["earned"] else "streak_day")
        return out
    return _wallet_answer(work, "zodory-streak", 10)


@routes_zodory.post("/flag")
def flag():
    """"Report this answer": what the reader chose to send goes to the owner's inbox and is not stored here."""
    def work(body, code):
        reason, answer, note = (str(body.get(k) or "").strip()[:n] for k, n in (("reason", 40), ("answer", 2000), ("note", 500)))
        if not answer:
            raise wallet.WalletError("answer", 400)
        try:
            mail = smtp_settings()
            send_text_email(os.getenv("ZODORY_REPORTS_EMAIL") or mail["reply_to"] or mail["sender_email"], "Zodory: an answer was reported",
                            f"Reason: {reason or 'none given'}\nNote: {note or 'none'}\n\nThe answer:\n{answer}")
        except Exception as exc:
            logger.error("zodory report email failed: %s", type(exc).__name__)
            raise wallet.WalletError("try_later", 503)
        return {}
    return _wallet_answer(work, "zodory-flag", 3)


@routes_zodory.post("/report")
def report():
    """A free sample, or the whole report when this wallet owns it."""
    def work(body, code):
        product = body.get("product")
        if product not in reports.NAMES:
            raise wallet.WalletError("unknown_product", 400)
        person = _reader(body.get("person"), date.today())
        partner = _person(body.get("partner")) if product == "ardhanarishvara_report" else None
        sample = body.get("sample") is not False
        owner = None if sample else wallet.find(code)
        out = reports.build(product, person, partner, sample=sample)
        if out is None:
            raise wallet.WalletError("not_ready", 409)
        if owner is not None:
            dates = [person["dob"]] + ([partner["dob"]] if partner else [])
            out["purchase_id"] = wallet.use_report(owner, product, body.get("purchase_id"), dates)
        return {"report": out}
    return _wallet_answer(work, "zodory-report", 20)


@routes_zodory.post("/count")
def count():
    """One more of something today. Nothing about who."""
    def work(body, code):
        counts.add(body.get("name"), body.get("detail"))
        return {}
    return _wallet_answer(work, "zodory-count", 60)


@routes_zodory.post("/admin/gift")
@admin_or_bridge_required
def admin_gift():
    body = request.get_json(silent=True) or {}
    try:
        return jsonify({"ok": True, "wallet": wallet.view(wallet.gift(body.get("code"), body.get("product")))})
    except wallet.WalletError as exc:
        return jsonify({"ok": False, "error": exc.code}), exc.status


@routes_zodory.get("/admin/counts")
@admin_or_bridge_required
def admin_counts():
    return jsonify({"ok": True, **counts.summary()})
