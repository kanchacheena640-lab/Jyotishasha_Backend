"""Owner-only Consult Desk: birth details -> rule-based summary, then client's questions -> AI answers."""
import re
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from modules.consult_desk import service
from modules.consult_desk.facts import build_facts
from modules.consult_desk.marks import parse_mark, save_mark, tally
from modules.consult_desk.prompt import LANGUAGES, build_prompt
from modules.consult_desk.summary import AREAS, build_summary, summary_for_prompt
from modules.consult_desk.topics import TOPICS, detect_topic
from modules.reviews import rate_limit
from routes.routes_app_version import admin_or_bridge_required
from services.birth_timezone_resolver import BirthTimezoneError

routes_consult_desk = Blueprint("routes_consult_desk", __name__)

MAX_HISTORY = 6
HOURLY_LIMIT = 60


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
    summary_only = data.get("summary_only") is True
    question = _clean(data.get("question"), 1000)
    if not question and not summary_only:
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
    history = [{"question": _clean(h.get("question"), 300), "answer": _clean(h.get("answer"), 500)}
               for h in (data.get("history") or []) if isinstance(h, dict)][-MAX_HISTORY:] \
        if isinstance(data.get("history"), list) else []

    try:
        facts = build_facts({"dob": dob, "tob": tob, "lat": lat, "lng": lng}, topic)
    except BirthTimezoneError as exc:
        return _bad(str(exc))
    summary = build_summary(facts)
    if summary_only:
        try:
            marks = tally()
        except SQLAlchemyError:  # the reading must not fail because of the record of marks
            db.session.rollback()
            current_app.logger.warning("consult_desk marks could not be read")
            marks = None
        return jsonify({"facts": facts, "summary": summary, "marks": marks, "prompt": None, "job_id": None}), 200
    checks = [{"id": c["id"], "answer": c["answer"]} for c in (data.get("checks") or [])
              if isinstance(c, dict) and c.get("id") in list(AREAS) and c.get("answer") in ("yes", "no")][:len(AREAS)] \
        if isinstance(data.get("checks"), list) else []
    args = dict(language=language, gender=gender, time_quality=time_quality,
                notes=_clean(data.get("notes"), 600), history=history,
                first_reading=summary_for_prompt(summary, checks))
    body = {"facts": facts, "prompt": build_prompt(facts, question, as_json=False, **args), "job_id": None}
    if not data.get("prompt_only"):
        if not rate_limit.allow("consult-desk", "admin", HOURLY_LIMIT, 3600):
            return _bad("Ek ghante ki limit puri ho gayi, thodi der baad try karo.", 429)
        body["job_id"] = service.start_job(build_prompt(facts, question, **args), facts)
    return jsonify(body), 200


@routes_consult_desk.route("/admin/api/consult-desk/marks", methods=["POST"])
@admin_or_bridge_required
def consult_desk_mark():
    mark = parse_mark(request.get_json(silent=True))
    if mark is None:
        return _bad("Nishaan save nahi hua.")
    save_mark(mark)
    return jsonify(tally()), 200


@routes_consult_desk.route("/admin/api/consult-desk/<job_id>", methods=["GET"])
@admin_or_bridge_required
def consult_desk_result(job_id):
    job = service.get_job(job_id) if re.fullmatch(r"[0-9a-f]{32}", job_id) else None
    if job is None:
        return jsonify({"error": "not_found"}), 404
    return jsonify(job), 200
