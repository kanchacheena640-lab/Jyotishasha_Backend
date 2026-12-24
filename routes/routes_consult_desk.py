"""Owner-only Consult Desk: birth details -> charts and a one-paragraph AI reading, then client's questions -> AI answers."""
import re
from datetime import datetime

from flask import Blueprint, jsonify, request

from modules.consult_desk import service
from modules.consult_desk.facts import build_facts
from modules.consult_desk.prompt import LANGUAGES, build_prompt, build_reading_prompt, parse_reading
from modules.consult_desk.topics import TOPICS, detect_topic
from modules.reviews import rate_limit
from routes.routes_app_version import admin_or_bridge_required
from services.birth_timezone_resolver import BirthTimezoneError

routes_consult_desk = Blueprint("routes_consult_desk", __name__)

MAX_HISTORY = 6
HOURLY_LIMIT = 60
LIMIT_MESSAGE = "Ek ghante ki limit puri ho gayi, thodi der baad try karo."


def _bad(message: str, code: int = 400):
    return jsonify({"error": "invalid_request", "message": message}), code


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
    dob, tob = str(data.get("dob") or ""), str(data.get("tob") or "")[:5]
    try:
        datetime.strptime(f"{dob} {tob}", "%Y-%m-%d %H:%M")
        lat, lng = float(data["lat"]), float(data["lng"])
    except (KeyError, TypeError, ValueError):
        return _bad("Birth date, time aur place sahi bharo.")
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
        facts = build_facts({"dob": dob, "tob": tob, "lat": lat, "lng": lng}, topic)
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


@routes_consult_desk.route("/admin/api/consult-desk/<job_id>", methods=["GET"])
@admin_or_bridge_required
def consult_desk_result(job_id):
    job = service.get_job(job_id) if re.fullmatch(r"[0-9a-f]{32}", job_id) else None
    if job is None:
        return jsonify({"error": "not_found"}), 404
    return jsonify(job), 200
