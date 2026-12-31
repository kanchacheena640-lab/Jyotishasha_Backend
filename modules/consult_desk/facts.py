"""Everything the astrologer (and the AI) needs for one question, as calculated facts.

No AI here. All positions come from the site's existing engines. The
placeholder `shadbala` in full_kundali_api is never used.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import transit_engine
from full_kundali_api import DASHA_SEQUENCE, DASHA_YEARS, calculate_planet_positions
from modules.consult_desk.topics import TOPICS
from modules.consult_desk.vargas import build_varga, varga_sign
from modules.payments.spouse_evidence import (
    aspect_targets, dignity, house_of_sign, house_sign,
)
from services.full_kundali_service import generate_full_kundali_payload
from summary_blocks import SIGN_LORDS

IST = timezone(timedelta(hours=5, minutes=30))
PAST_YEARS = 12
FUTURE_YEARS = 10
RECENT_DAYS = 150  # the first reading explains the client's last five months
SLOW_PLANETS = ("Jupiter", "Saturn", "Rahu", "Ketu")


def dmy(iso: str) -> str:
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%m-%Y")


def _d(iso: str) -> date:
    return datetime.strptime(iso, "%Y-%m-%d").date()


def _is_asc(p: dict) -> bool:
    return "Ascendant" in str(p.get("name"))


def pratyantars(antar_lord: str, start: str, end: str) -> list:
    """Vimshottari pratyantar dashas inside one antardasha."""
    first, last = _d(start), _d(end)
    days = (last - first).days
    i0 = DASHA_SEQUENCE.index(antar_lord)
    out, elapsed = [], 0.0
    for k in range(9):
        lord = DASHA_SEQUENCE[(i0 + k) % 9]
        nxt = elapsed + days * DASHA_YEARS[lord] / 120
        out.append({
            "planet": lord,
            "start": (first + timedelta(days=round(elapsed))).isoformat(),
            "end": (first + timedelta(days=round(nxt))).isoformat(),
        })
        elapsed = nxt
    return out


def _state(start: str, end: str, today: date) -> str:
    return "past" if _d(end) <= today else "future" if _d(start) > today else "current"


def _dasha(mahadashas: list, today: date) -> dict:
    """Antardashas around today, plus pratyantars from five months ago to the end of the current antardasha.

    Every period gets an id; the AI must point to an id, so it cannot make up a date.
    """
    lo, hi = today - timedelta(days=365 * PAST_YEARS), today + timedelta(days=365 * FUTURE_YEARS)
    recent = today - timedelta(days=RECENT_DAYS)
    antars, current, praty = [], None, []
    for md in mahadashas:
        for ad in md["antardashas"]:
            start, end = _d(ad["start"]), _d(ad["end"])
            if end < lo or start > hi:
                continue
            row = {
                "id": f"A{len(antars) + 1}", "mahadasha": md["mahadasha"], "antardasha": ad["planet"],
                "start": ad["start"], "end": ad["end"], "state": _state(ad["start"], ad["end"], today),
            }
            antars.append(row)
            if row["state"] == "current":
                current = {**row, "mahadasha_start": md["start"], "mahadasha_end": md["end"]}
            if row["state"] == "future" or end <= recent:
                continue
            for p in pratyantars(ad["planet"], ad["start"], ad["end"]):
                if _d(p["end"]) > recent:
                    praty.append({"id": f"P{len(praty) + 1}", "mahadasha": md["mahadasha"], "antardasha": ad["planet"],
                                  "pratyantar": p["planet"], "start": p["start"], "end": p["end"],
                                  "state": _state(p["start"], p["end"], today)})
    return {"current": current, "antardashas": antars, "pratyantars": praty}


def dasha_tree(mahadashas: list, dob: str, today: date) -> list:
    """Every mahadasha -> antardasha -> pratyantar from birth on, for the page and the PDF (not for the AI)."""
    def row(planet, start, end, **more):
        return {"planet": planet, "start": max(start, dob), "end": end, "state": _state(start, end, today), **more}

    return [row(md["mahadasha"], md["start"], md["end"], antardashas=[
        row(ad["planet"], ad["start"], ad["end"], pratyantars=[
            row(p["planet"], p["start"], p["end"])
            for p in pratyantars(ad["planet"], ad["start"], ad["end"]) if p["end"] > dob])
        for ad in md["antardashas"] if ad["end"] > dob])
        for md in mahadashas if md["end"] > dob]


def _transits(lagna: str, moon_sign: str, today: date, long_past: bool = False) -> dict:
    now = transit_engine.get_current_positions()["positions"]
    current = [{
        "planet": name, "sign": p["rashi"], "degree": p["degree"], "motion": p["motion"],
        "house_from_lagna": house_of_sign(lagna, p["rashi"]),
        "house_from_moon": house_of_sign(moon_sign, p["rashi"]),
    } for name, p in now.items()]
    recent = (today - timedelta(days=RECENT_DAYS)).isoformat()
    rows = []
    # Mars moves fast, so only its last five months matter: it often times the trouble.
    for planet in ("Mars", *SLOW_PLANETS):
        past = [s for s in transit_engine._get_rashi_transits(planet, direction="backward", count=5)
                if s["exit_date"] >= recent or (long_past and planet != "Mars")]
        here = transit_engine.get_current_sign_residency(planet)
        ahead = [] if planet == "Mars" else transit_engine._get_rashi_transits(planet, count=3)
        for state, stays in (("past", past[::-1]), ("current", [here] if here else []), ("future", ahead)):
            for s in stays:
                rows.append({
                    "id": f"T{len(rows) + 1}", "planet": planet, "sign": s["to_rashi"],
                    "start": s["entering_date"], "end": s["exit_date"], "state": state,
                    "house_from_lagna": house_of_sign(lagna, s["to_rashi"]),
                    "house_from_moon": house_of_sign(moon_sign, s["to_rashi"]),
                })
    return {"current": current, "stays": rows}


def birth_time_sensitivity(dob: str, tob: str, lat: float, lng: float, vargas: list) -> list:
    """Charts whose lagna changes if the birth time is off by 5 or 10 minutes."""
    base = datetime.strptime(f"{dob} {tob}", "%Y-%m-%d %H:%M")

    def lagnas(minutes: int) -> dict:
        t = base + timedelta(minutes=minutes)
        rows = calculate_planet_positions(t.strftime("%Y-%m-%d"), t.strftime("%H:%M"), lat, lng)
        asc = next(p for p in rows if _is_asc(p))
        return {v: varga_sign(asc["longitude"], v) for v in vargas}

    at_birth, out = lagnas(0), {}
    for minutes in (5, 10):
        for shifted in (lagnas(-minutes), lagnas(minutes)):
            for v in vargas:
                if v not in out and shifted[v] != at_birth[v]:
                    out[v] = minutes
    return [{"varga": v, "changes_within_minutes": out[v]} for v in vargas if v in out]


def build_facts(birth: dict, topic: str, today: date | None = None, more_topics: tuple = (),
                long_past: bool = False) -> dict:
    """birth: {dob: YYYY-MM-DD, tob: HH:MM, lat, lng}. Raises BirthTimezoneError on bad birth data.

    more_topics only add their divisional charts (the PDF shows the charts of every question asked).
    long_past also gives the slow planets' earlier signs, for an answer about past years.
    """
    today = today or datetime.now(IST).date()
    spec = TOPICS[topic]
    lat, lng = float(birth["lat"]), float(birth["lng"])
    kundali = generate_full_kundali_payload({
        "name": "", "dob": birth["dob"], "tob": birth["tob"], "lat": lat, "lng": lng, "language": "en",
    })
    planets = kundali["chart_data"]["planets"]
    grahas = [p for p in planets if not _is_asc(p)]
    asc = next(p for p in planets if _is_asc(p))
    lagna, moon_sign = kundali["lagna_sign"], kundali["rashi"]

    rows = []
    for p in grahas:
        lord_of = [h for h in range(1, 13) if SIGN_LORDS[house_sign(lagna, h)] == p["name"]]
        rows.append({
            "name": p["name"], "sign": p["sign"], "house": p["house"], "degree": p["degree"],
            "nakshatra": p["nakshatra"], "pada": p["pada"], "retrograde": p["retrograde"],
            "combust": p["combust"], "dignity": dignity(p["name"], p["sign"]), "lord_of": lord_of,
            "aspects_houses": sorted(aspect_targets(p["name"], p["house"])),
            "navamsa_sign": varga_sign(p["longitude"], "D9"),
            "vargottama": varga_sign(p["longitude"], "D9") == p["sign"],
        })
    by_name = {r["name"]: r for r in rows}
    moon = next(p for p in grahas if p["name"] == "Moon")
    manglik = kundali["yogas"]["manglik_dosh"]

    houses = []
    for h in range(1, 13):
        lord = SIGN_LORDS[house_sign(lagna, h)]
        houses.append({
            "house": h, "sign": house_sign(lagna, h), "lord": lord, "lord_in_house": by_name[lord]["house"],
            "occupants": [r["name"] for r in rows if r["house"] == h],
            "aspected_by": [r["name"] for r in rows if h in r["aspects_houses"]],
        })

    varga_names = list(dict.fromkeys(["D1", "D9"] + [v for t in (topic, *more_topics) for v in TOPICS[t]["vargas"]]))
    yogas = [y["heading"].split(" is present")[0] for y in kundali["yogas"].values()
             if isinstance(y, dict) and y.get("is_active") is True and y.get("heading")]
    sadhesati = kundali["yogas"].get("sadhesati") or {}
    dob = _d(birth["dob"])
    mahadashas = kundali["dasha_summary"]["mahadashas"]
    return {
        "today": today.isoformat(),
        "age": today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day)),
        "topic": topic, "focus_houses": spec["houses"], "karakas": spec["karakas"],
        "lagna": {"sign": lagna, "degree": asc["degree"], "nakshatra": asc["nakshatra"], "pada": asc["pada"]},
        "moon_sign": moon_sign,
        # Exact degree in the sign, for the matching (the chart's own degree is rounded).
        "moon": {"rashi": moon["sign"], "degree": moon["longitude"] % 30, "nakshatra": moon["nakshatra"], "pada": moon["pada"]},
        "mangal": {"strength": manglik["evaluation"]["final_strength"], "eased_by": manglik["evaluation"]["mitigations"],
                   "from_lagna": manglik["context"]["mars_house_from_lagna"],
                   "from_moon": manglik["context"]["mars_house_from_moon"]},
        "planets": rows, "houses": houses,
        "vargas": [build_varga(planets, v) for v in varga_names],
        "yogas": yogas,
        "sadhesati": {"status": sadhesati.get("status"), "phase": sadhesati.get("phase")},
        "dasha": {**_dasha(mahadashas, today), "tree": dasha_tree(mahadashas, birth["dob"], today)},
        "transits": _transits(lagna, moon_sign, today, long_past),
        "time_sensitivity": birth_time_sensitivity(birth["dob"], birth["tob"], lat, lng, varga_names),
    }


def known_periods(facts: dict) -> dict:
    """id -> {label, start, end} for every dated period in the facts (of both people for a Kundali Milan)."""
    if "match" in facts:
        return {**known_periods(facts["boy"]), **known_periods(facts["girl"])}
    out = {}
    for r in facts["dasha"]["antardashas"]:
        out[r["id"]] = {"label": f"{r['mahadasha']} / {r['antardasha']}", "start": r["start"], "end": r["end"]}
    for r in (*facts["dasha"]["pratyantars"], *facts["dasha"].get("later_pratyantars", ())):  # later: Ask Now only
        out[r["id"]] = {"label": f"{r['mahadasha']} / {r['antardasha']} / {r['pratyantar']}",
                        "start": r["start"], "end": r["end"]}
    for r in facts["transits"]["stays"]:
        out[r["id"]] = {"label": f"{r['planet']} in {r['sign']}", "start": r["start"], "end": r["end"]}
    return out
