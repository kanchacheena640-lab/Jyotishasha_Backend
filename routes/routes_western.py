# routes/routes_western.py
"""Maths for the western app: chart, season of life and match. No login, and
nothing that is sent here is stored or logged."""

from datetime import date

from flask import Blueprint, jsonify, request

from modules.western.chart import WesternInputError, birth_chart, match, season

routes_western = Blueprint("routes_western", __name__, url_prefix="/api/western")


def _person(raw):
    if not isinstance(raw, dict) or not raw.get("dob"):
        raise WesternInputError("dob is required (YYYY-MM-DD)")
    person = {"dob": raw["dob"], "tob": raw.get("tob") or None}
    for key, name, limit in (("lat", "latitude", 90), ("lon", "longitude", 180)):
        value = raw.get(name)
        if value is None:
            person[key] = None
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) <= limit:
            raise WesternInputError(f"{name} must be a number within {limit}")
        person[key] = float(value)
    return person


def _answer(work):
    try:
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise WesternInputError("send a JSON object")
        return jsonify({"ok": True, **work(body)})
    except WesternInputError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@routes_western.post("/chart")
def western_chart():
    return _answer(lambda b: {"chart": birth_chart(**_person(b))})


@routes_western.post("/season")
def western_season():
    return _answer(lambda b: {"season": season(on=b.get("date") or date.today().isoformat(), **_person(b))})


@routes_western.post("/match")
def western_match():
    return _answer(lambda b: {"match": match(_person(b.get("first")), _person(b.get("second")))})
