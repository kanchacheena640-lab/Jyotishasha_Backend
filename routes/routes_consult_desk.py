"""Owner-only Consult Desk (one client, or a boy and a girl for Kundali Milan): birth details -> charts and a first AI reading, client's questions -> AI answers, and all of it as a PDF to save or email."""
import re
import time
from datetime import datetime

from flask import Blueprint, Response, jsonify, request

from modules.consult_desk import mail, service
from modules.consult_desk.facts import IST, build_facts
from modules.consult_desk.milan import build_milan
from modules.consult_desk.pdf import build_milan_pdf, build_pdf
from modules.consult_desk.prompt import (
    LANGUAGES, MILAN_READING_KEYS, build_milan_reading_prompt, build_prompt, build_reading_prompt, parse_milan_reading,
    parse_reading,
)
from modules.consult_desk.topics import TOPICS, detect_topic
from modules.reviews import rate_limit
from modules.services import asknow_desk, chat_engine
from routes.routes_app_version import admin_or_bridge_required
from services.birth_timezone_resolver import BirthTimezoneError

routes_consult_desk = Blueprint("routes_consult_desk", __name__)

MAX_HISTORY = 6
HOURLY_LIMIT = 60
HOURLY_EMAIL_LIMIT = 30
MAX_PDF_QUESTIONS = 30
HOURLY_ASKNOW_TESTS = 90


def _desk_engine(model: str):
    return lambda birth, question, categories: asknow_desk.answer(
        chat_engine._get_client().with_options(timeout=service.AI_TIMEOUT_SECONDS, max_retries=0), model, birth, question,
        categories, short=True)  # the wording the app gets


ASKNOW_ENGINES = {
    "old": lambda birth, question, categories: chat_engine.classic_answer(birth, question),
    "new": _desk_engine(chat_engine._MODEL),
    "new_big": _desk_engine(service.DEFAULT_MODEL),
}
BIRTH_MESSAGE = "Birth date, time aur place sahi bharo."
COUPLE_MESSAGE = "Ladke aur ladki dono ki birth date, time aur place sahi bharo."
LIMIT_MESSAGE = "Ek ghante ki limit puri ho gayi, thodi der baad try karo."


def _bad(message: str, code: int = 400):
    return jsonify({"error": "invalid_request", "message": message}), code


def _birth(data: dict) -> dict | None:
    dob, tob = str(data.get("dob") or ""), str(data.get("tob") or "")[:5]
    try:
        datetime.strptime(f"{dob} {tob}", "%Y-%m-%d %H:%M")
        return {"dob": dob, "tob": tob, "lat": float(data["lat"]), "lng": float(data["lng"])}
    except (KeyError, TypeError, ValueError):
        return None


def _is_milan(data: dict) -> bool:
    return "boy" in data or "girl" in data


def _couple(data: dict) -> dict | None:
    """{"boy"|"girl": {birth, name, place, approx}}, or None if either one's birth details are not usable."""
    people = {}
    for side in ("boy", "girl"):
        p = data.get(side)
        birth = _birth(p) if isinstance(p, dict) else None
        if birth is None:
            return None
        people[side] = {"birth": birth, "name": _clean(p.get("name"), 80), "place": _clean(p.get("place"), 200),
                        "approx": p.get("time_quality") == "approx"}
    return people


def _clean(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


@routes_consult_desk.route("/admin/api/consult-desk", methods=["POST"])
@admin_or_bridge_required
def consult_desk_ask():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _bad("Request body missing.")
    reading = data.get("reading") is True
    question = _clean(data.get("question"), 1000)
    if not question and not reading:
        return _bad("Client ka sawal likho.")
    couple = _couple(data) if _is_milan(data) else None
    birth = None if _is_milan(data) else _birth(data)
    if couple is None and birth is None:
        return _bad(COUPLE_MESSAGE if _is_milan(data) else BIRTH_MESSAGE)
    language = data.get("language") or "hi"
    topic = data.get("topic") or "auto"
    if language not in LANGUAGES or (topic != "auto" and topic not in TOPICS):
        return _bad("Unknown language or topic.")
    if topic == "auto":
        topic = detect_topic(question)
        if couple and topic == "general":
            topic = "marriage"
    gender = data.get("gender") if data.get("gender") in ("male", "female") else ""
    time_quality = {side: "approx" if p["approx"] else "exact" for side, p in couple.items()} if couple \
        else "approx" if data.get("time_quality") == "approx" else "exact"
    history = [{"question": _clean(h.get("question"), 300), "answer": _clean(h.get("answer"), 3000)}
               for h in (data.get("history") or []) if isinstance(h, dict)][-MAX_HISTORY:] \
        if isinstance(data.get("history"), list) else []

    try:
        facts = build_milan(couple["boy"]["birth"], couple["girl"]["birth"], topic) if couple else build_facts(birth, topic)
    except BirthTimezoneError as exc:
        return _bad(str(exc))
    if reading:
        if not rate_limit.allow("consult-desk", "admin", HOURLY_LIMIT, 3600):
            return _bad(LIMIT_MESSAGE, 429)
        prompt = build_milan_reading_prompt(facts, language, time_quality) if couple \
            else build_reading_prompt(facts, language, gender, time_quality)
        parse = parse_milan_reading if couple else parse_reading
        return jsonify({"facts": facts, "prompt": None, "job_id": service.start_job(prompt, facts, parse)}), 200
    args = dict(language=language, gender=gender, time_quality=time_quality,
                notes=_clean(data.get("notes"), 600), history=history)
    body = {"facts": facts, "prompt": build_prompt(facts, question, as_json=False, **args), "job_id": None}
    if not data.get("prompt_only"):
        if not rate_limit.allow("consult-desk", "admin", HOURLY_LIMIT, 3600):
            return _bad(LIMIT_MESSAGE, 429)
        body["job_id"] = service.start_job(build_prompt(facts, question, **args), facts)
    return jsonify(body), 200


def _consultation_pdf(data) -> tuple:
    """(PDF bytes, None) or (None, error message), from the texts the page sends back."""
    if not isinstance(data, dict):
        return None, BIRTH_MESSAGE
    couple = _couple(data) if _is_milan(data) else None
    birth = None if _is_milan(data) else _birth(data)
    if couple is None and birth is None:
        return None, COUPLE_MESSAGE if _is_milan(data) else BIRTH_MESSAGE
    language = data.get("language") or "hi"
    if language not in LANGUAGES:
        return None, "Unknown language or topic."
    turns = [{"question": _clean(t.get("question"), 1000), "say_to_client": _clean(t.get("say_to_client"), 3000),
              "planetary_reason": _clean(t.get("planetary_reason"), 3000),
              "vedic_rule": _clean(t.get("vedic_rule"), 3000),
              "topic": t.get("topic") if t.get("topic") in TOPICS else "general"}
             for t in (data.get("turns") if isinstance(data.get("turns"), list) else [])[:MAX_PDF_QUESTIONS]
             if isinstance(t, dict)]
    reading = data.get("reading")
    try:
        if couple:
            parts = {k: _clean(reading.get(k), 3000) for k in MILAN_READING_KEYS} if isinstance(reading, dict) else {}
            return build_milan_pdf(couple, language, parts, turns), None
        return build_pdf(birth, language, _clean(data.get("name"), 80), _clean(data.get("place"), 200),
                         data.get("time_quality") == "approx", _clean(reading, 3000), turns), None
    except BirthTimezoneError as exc:
        return None, str(exc)


@routes_consult_desk.route("/admin/api/consult-desk/pdf", methods=["POST"])
@admin_or_bridge_required
def consult_desk_pdf():
    """The finished consultation as a PDF. Nothing is stored."""
    pdf, error = _consultation_pdf(request.get_json(silent=True))
    if error:
        return _bad(error)
    return Response(pdf, mimetype="application/pdf", headers={"Cache-Control": "no-store"})


@routes_consult_desk.route("/admin/api/consult-desk/email", methods=["POST"])
@admin_or_bridge_required
def consult_desk_email():
    """Email the same PDF to the client. The page polls the job to learn if it was sent."""
    data = request.get_json(silent=True)
    to_email = str(data.get("email") or "").strip() if isinstance(data, dict) else ""
    if not mail.valid_email(to_email):
        return _bad("Client ka email sahi likho.")
    pdf, error = _consultation_pdf(data)
    if error:
        return _bad(error)
    if not rate_limit.allow("consult-desk-email", "admin", HOURLY_EMAIL_LIMIT, 3600):
        return _bad(LIMIT_MESSAGE, 429)
    name, language, date_dmy = _clean(data.get("name"), 80), data.get("language") or "hi", datetime.now(IST).strftime("%d-%m-%Y")
    return jsonify({"job_id": service.start_task(
        lambda: mail.send_summary(to_email, name, language, date_dmy, pdf))}), 200


@routes_consult_desk.route("/admin/api/consult-desk/asknow-test", methods=["POST"])
@admin_or_bridge_required
def asknow_test():
    """One question through one Ask Now engine, to compare the old and new answers. No user, quota or history."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    birth, question = _birth(data), _clean(data.get("question"), 1000)
    if birth is None or not question:
        return _bad(BIRTH_MESSAGE if birth is None else "Sawal likho.")
    if data.get("engine") not in ASKNOW_ENGINES:
        return _bad("Unknown engine.")
    if not rate_limit.allow("asknow-test", "admin", HOURLY_ASKNOW_TESTS, 3600):
        return _bad(LIMIT_MESSAGE, 429)
    run = ASKNOW_ENGINES[data["engine"]]
    birth = {**birth, "name": "", "pob": "", "tz": "+05:30"}
    categories = chat_engine._get_active_concern_categories()

    def task():
        started = time.monotonic()
        text = run(birth, question, categories)["answer"]
        return {"text": text, "seconds": round(time.monotonic() - started, 1)}

    return jsonify({"job_id": service.start_task(task)}), 200


@routes_consult_desk.route("/admin/api/consult-desk/<job_id>", methods=["GET"])
@admin_or_bridge_required
def consult_desk_result(job_id):
    job = service.get_job(job_id) if re.fullmatch(r"[0-9a-f]{32}", job_id) else None
    if job is None:
        return jsonify({"error": "not_found"}), 404
    return jsonify(job), 200
