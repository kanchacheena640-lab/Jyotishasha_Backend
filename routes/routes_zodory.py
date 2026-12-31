"""Chart, today and match for the Zodory app and its web pages. No login, and nothing that is sent
here is stored or logged."""

from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from modules.reviews import rate_limit
from modules.zodory import reading
from modules.zodory.chart import WesternInputError, birth_chart, match, parse_date, season

routes_zodory = Blueprint("routes_zodory", __name__, url_prefix="/api/zodory")
PER_MINUTE = 40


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


def _day(body):
    """The reader's own date; a phone can be at most a day off the server's."""
    on = parse_date(body.get("date") or date.today().isoformat(), "date")
    offset = body.get("utc_offset") or 0
    if isinstance(offset, bool) or not isinstance(offset, int) or not -720 <= offset <= 840:
        raise WesternInputError("utc_offset must be minutes between -720 and 840")
    return on, offset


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
        person, (on, offset) = _person(body), _day(body)
        chart = birth_chart(**person)
        life = season(on=on.isoformat(), **person)
        return {"chart": chart, "big_three": reading.big_three(chart), "year": reading.year(life),
                "saturn_returns": life["saturn_returns"], "transits": life["transits"],
                "today": reading.today(chart, on, offset)}
    return _answer(work)


@routes_zodory.post("/match")
def zodory_match():
    return _answer(lambda b: {"match": reading.match_reading(match(_person(b.get("first")), _person(b.get("second"))))})
