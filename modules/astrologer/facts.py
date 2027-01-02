"""The app sends only positions. Everything else (lords, aspects, divisional charts, transits) is worked out here,
so nothing the phone sends is ever put into the prompt as free text."""
from __future__ import annotations

import re
from datetime import date

import transit_engine
from full_kundali_api import get_nakshatra_pada
from modules.consult_desk.facts import dmy
from modules.consult_desk.topics import TOPICS, detect_topic
from modules.consult_desk.vargas import VARGA_LABELS, build_varga, varga_sign
from modules.payments.spouse_evidence import SIGN_ORDER, aspect_targets, house_of_sign, house_sign
from summary_blocks import SIGN_LORDS

GRAHAS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")
# The app's own words, so the AI says what the screen says. "neutral" is left out.
DIGNITY = {"exalted": "exalted", "debilitated": "debilitated", "mool": "moolatrikona", "own": "own sign",
           "friend": "in a friend's sign", "enemy": "in an enemy's sign"}
LEVELS = ("mahadasha", "antardasha", "pratyantar")
_YOGA = re.compile(r"^[A-Za-z][A-Za-z0-9_ -]{0,59}$")


class FactsError(ValueError):
    pass


def _number(value, low, high, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value < high:
        raise FactsError(name)
    return value


def _sign(value, name) -> int:
    if not isinstance(value, int):
        raise FactsError(name)
    return _number(value, 0, 12, name)


def _day(value, name) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise FactsError(name)


def read(raw) -> dict:
    """The app's facts, checked. Raises FactsError."""
    if not isinstance(raw, dict) or not isinstance(raw.get("planets"), list):
        raise FactsError("facts")
    rows = {p.get("name"): p for p in raw["planets"] if isinstance(p, dict) and isinstance(p.get("name"), str)}
    if set(rows) != set(GRAHAS) or len(raw["planets"]) != len(GRAHAS):
        raise FactsError("planets")
    planets = [{"name": n, "longitude": _sign(rows[n].get("sign"), "sign") * 30 + _number(rows[n].get("deg"), 0, 30.0001, "deg"),
                "sign": SIGN_ORDER[rows[n]["sign"]], "retrograde": rows[n].get("retro") is True,
                "combust": rows[n].get("combust") is True,
                "dignity": DIGNITY.get(rows[n].get("dignity") if isinstance(rows[n].get("dignity"), str) else "")}
               for n in GRAHAS]
    out = {"tob_known": raw.get("tob_known") is True, "planets": planets, "lagna": None, "dasha": [], "next": [],
           "yogas": [], "points": None}
    if not out["tob_known"]:
        return out
    sign = _sign(raw.get("lagna_sign"), "lagna_sign")
    out["lagna"] = SIGN_ORDER[sign]
    if raw.get("lagna_deg") is not None:
        planets.append({"name": "Ascendant (Lagna)", "sign": out["lagna"],
                        "longitude": sign * 30 + _number(raw["lagna_deg"], 0, 30.0001, "lagna_deg")})
    running = raw.get("running_dasha") or {}
    if not isinstance(running, dict):
        raise FactsError("running_dasha")
    for level in LEVELS:
        if running.get(level) is None:
            break
        if running[level] not in GRAHAS:
            raise FactsError("running_dasha")
        until = running.get(f"{level}_until")
        out["dasha"].append((level, running[level], _day(until, "running_dasha") if until else None))
    for a in (raw.get("next_antardashas") or [])[:4]:
        if not isinstance(a, dict) or a.get("mahadasha") not in GRAHAS or a.get("antardasha") not in GRAHAS:
            raise FactsError("next_antardashas")
        out["next"].append((a["mahadasha"], a["antardasha"], _day(a.get("start"), "start"), _day(a.get("end"), "end")))
    yogas = raw.get("yogas") or []
    if not isinstance(yogas, list) or any(not isinstance(y, str) or not _YOGA.match(y) for y in yogas):
        raise FactsError("yogas")
    out["yogas"] = yogas[:20]
    points = raw.get("ashtakavarga")
    if points is not None:
        if not isinstance(points, list) or len(points) != 12:
            raise FactsError("ashtakavarga")
        out["points"] = [_number(n, 0, 57, "ashtakavarga") for n in points]  # by sign, Aries first
    return out


def _nth(start: int, house: int) -> str:
    """Which aspect it is: "7th", counted from the planet's own house."""
    n = (house - start) % 12 + 1
    return f"{n}{'rd' if n == 3 else 'th'}"


def _planet_line(p: dict, lagna) -> str:
    nakshatra, pada = get_nakshatra_pada(p["longitude"])
    bits = [f"{p['name']}: {p['sign']} {p['longitude'] % 30:.1f}°, {nakshatra} pada {pada}"]
    if lagna:
        house = house_of_sign(lagna, p["sign"])
        lord_of = [h for h in range(1, 13) if SIGN_LORDS[house_sign(lagna, h)] == p["name"]]
        bits.append(f"house {house}")
        if lord_of:
            bits.append("lord of " + ", ".join(map(str, lord_of)))
        bits.append("aspects houses " + ", ".join(
            f"{h} ({_nth(house, h)})" for h in sorted(aspect_targets(p["name"], house))))
    if p["dignity"]:
        bits.append(p["dignity"])
    bits += [word for word in ("retrograde", "combust") if p.get(word) and not (word == "retrograde" and p["name"] in ("Rahu", "Ketu"))]
    bits.append(f"navamsa {varga_sign(p['longitude'], 'D9')}")
    return "- " + "; ".join(bits)


def text(facts: dict, question: str, today: date, sky=None) -> str:
    """The facts the AI may use, and no others."""
    lagna, grahas = facts["lagna"], [p for p in facts["planets"] if p["name"] in GRAHAS]
    moon = next(p["sign"] for p in grahas if p["name"] == "Moon")
    topic = detect_topic(question)
    spec = TOPICS[topic]
    L = [f"Today: {dmy(today.isoformat())}. Moon sign: {moon}. Ayanamsa: Lahiri. Whole-sign houses."]
    L.append(f"Lagna: {lagna}." if lagna else
             "BIRTH TIME UNKNOWN: there is no lagna, no house and no dasha. Never name one. The Moon's degree can be off by "
             "several degrees.")
    L += ["", "PLANETS", *(_planet_line(p, lagna) for p in grahas)]
    if lagna:
        L += ["", "HOUSES"]
        where = {p["name"]: house_of_sign(lagna, p["sign"]) for p in grahas}
        for h in range(1, 13):
            sign = house_sign(lagna, h)
            row = (f"- {h} ({sign}): lord {SIGN_LORDS[sign]} in house {where[SIGN_LORDS[sign]]}; occupants "
                   f"{', '.join(n for n in GRAHAS if where[n] == h) or 'none'}; aspected by "
                   f"{', '.join(f'{n} ({_nth(where[n], h)})' for n in GRAHAS if h in aspect_targets(n, where[n])) or 'none'}")
            L.append(row + (f"; ashtakavarga {facts['points'][SIGN_ORDER.index(sign)]} points" if facts["points"] else ""))
        if any(p["name"] not in GRAHAS for p in facts["planets"]):
            for varga in dict.fromkeys(["D9", *spec["vargas"]]):
                v = build_varga(facts["planets"], varga)
                L += ["", f"{varga} {VARGA_LABELS[varga]}: lagna {v['lagna']}",
                      "; ".join(f"{p['name']} {p['sign']} (house {p['house']})" for p in v["planets"])]
        L += ["", f"USUAL HOUSES FOR THIS QUESTION: {', '.join(map(str, spec['houses']))}. "
                  f"Significators: {', '.join(spec['karakas'])}."]
        if facts["yogas"]:
            L.append("YOGAS FOUND: " + ", ".join(facts["yogas"]))
        L += ["", "RUNNING DASHA", *(f"- {level}: {planet}" + (f", until {dmy(until)}" if until else "")
                                     for level, planet, until in facts["dasha"])]
        L += [f"- later: {md} / {ad}, {dmy(a)} to {dmy(b)}" for md, ad, a, b in facts["next"]]
    L += ["", "TRANSITS TODAY"]
    for name, p in (sky or transit_engine.get_current_positions()["positions"]).items():
        L.append(f"- {name}: {p['rashi']}, house {house_of_sign(moon, p['rashi'])} from the Moon"
                 + (f", {house_of_sign(lagna, p['rashi'])} from lagna" if lagna else ""))
    return "\n".join(L)
