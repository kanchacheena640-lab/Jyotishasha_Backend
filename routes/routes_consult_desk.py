"""Owner-only Consult Desk: birth details -> charts and a first AI reading, client's questions -> AI answers, and all of it as a PDF to save or email."""
import re
from datetime import datetime

from flask import Blueprint, Response, jsonify, request

from modules.consult_desk import mail, service
from modules.consult_desk.facts import IST, build_facts
from modules.consult_desk.pdf import build_pdf
from modules.consult_desk.prompt import LANGUAGES, build_prompt, build_reading_prompt, parse_reading
from modules.consult_desk.topics import TOPICS, detect_topic
from modules.reviews import rate_limit
from routes.routes_app_version import admin_or_bridge_required
from services.birth_timezone_resolver import BirthTimezoneError

routes_consult_desk = Blueprint("routes_consult_desk", __name__)

MAX_HISTORY = 6
HOURLY_LIMIT = 60
HOURLY_EMAIL_LIMIT = 30
MAX_PDF_QUESTIONS = 30
BIRTH_MESSAGE = "Birth date, time aur place sahi bharo."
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
    birth = _birth(data)
    if birth is None:
        return _bad(BIRTH_MESSAGE)
    language = data.get("language") or "hi"
    topic = data.get("topic") or "auto"
    if language not in LANGUAGES or (topic != "auto" and topic not in TOPICS):
        return _bad("Unknown language or topic.")
    if topic == "auto":
        topic = detect_topic(question)
    gender = data.get("gender") if data.get("gender") in ("male", "female") else ""
    time_quality = "approx" if data.get("time_quality") == "approx" else "exact"
    history = [{"question": _clean(h.get("question"), 300), "answer": _clean(h.get("answer"), 1500)}
               for h in (data.get("history") or []) if isinstance(h, dict)][-MAX_HISTORY:] \
        if isinstance(data.get("history"), list) else []

    try:
        facts = build_facts(birth, topic)
    except BirthTimezoneError as exc:
        return _bad(str(exc))
    if reading:
        if not rate_limit.allow("consult-desk", "admin", HOURLY_LIMIT, 3600):
            return _bad(LIMIT_MESSAGE, 429)
        prompt = build_reading_prompt(facts, language, gender, time_quality)
        return jsonify({"facts": facts, "prompt": None, "job_id": service.start_job(prompt, facts, parse_reading)}), 200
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
    birth = _birth(data) if isinstance(data, dict) else None
    if birth is None:
        return None, BIRTH_MESSAGE
    language = data.get("language") or "hi"
    if language not in LANGUAGES:
        return None, "Unknown language or topic."
    turns = [{"question": _clean(t.get("question"), 1000), "say_to_client": _clean(t.get("say_to_client"), 3000),
              "planetary_reason": _clean(t.get("planetary_reason"), 3000),
              "vedic_rule": _clean(t.get("vedic_rule"), 3000),
              "topic": t.get("topic") if t.get("topic") in TOPICS else "general"}
             for t in (data.get("turns") if isinstance(data.get("turns"), list) else [])[:MAX_PDF_QUESTIONS]
             if isinstance(t, dict)]
    try:
        return build_pdf(birth, language, _clean(data.get("name"), 80), _clean(data.get("place"), 200),
                         data.get("time_quality") == "approx", _clean(data.get("reading"), 3000), turns), None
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


@routes_consult_desk.route("/admin/api/consult-desk/<job_id>", methods=["GET"])
@admin_or_bridge_required
def consult_desk_result(job_id):
    job = service.get_job(job_id) if re.fullmatch(r"[0-9a-f]{32}", job_id) else None
    if job is None:
        return jsonify({"error": "not_found"}), 404
    return jsonify(job), 200
