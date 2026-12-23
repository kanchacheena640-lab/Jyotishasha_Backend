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


def _dasha(mahadashas: list, today: date) -> dict:
    """Antardashas around today, plus pratyantars of the current one.

    Every period gets an id; the AI must point to an id, so it cannot make up a date.
    """
    lo, hi = today - timedelta(days=365 * PAST_YEARS), today + timedelta(days=365 * FUTURE_YEARS)
    antars, current, praty = [], None, []
    for md in mahadashas:
        for ad in md["antardashas"]:
            start, end = _d(ad["start"]), _d(ad["end"])
            if end < lo or start > hi:
                continue
            state = "past" if end <= today else "future" if start > today else "current"
            row = {
                "id": f"A{len(antars) + 1}", "mahadasha": md["mahadasha"], "antardasha": ad["planet"],
                "start": ad["start"], "end": ad["end"], "state": state,
            }
            antars.append(row)
            if state == "current":
                current = {**row, "mahadasha_start": md["start"], "mahadasha_end": md["end"]}
    if current:
        for i, p in enumerate(pratyantars(current["antardasha"], current["start"], current["end"]), 1):
            if _d(p["end"]) > today:
                praty.append({"id": f"P{i}", "mahadasha": current["mahadasha"],
                              "antardasha": current["antardasha"], "pratyantar": p["planet"],
                              "start": p["start"], "end": p["end"],
                              "state": "current" if _d(p["start"]) <= today else "future"})
    return {"current": current, "antardashas": antars, "pratyantars": praty}


def _transits(lagna: str, moon_sign: str) -> dict:
    now = transit_engine.get_current_positions()["positions"]
    current = [{
        "planet": name, "sign": p["rashi"], "degree": p["degree"], "motion": p["motion"],
        "house_from_lagna": house_of_sign(lagna, p["rashi"]),
        "house_from_moon": house_of_sign(moon_sign, p["rashi"]),
    } for name, p in now.items()]
    upcoming = []
    for planet in SLOW_PLANETS:
        stays = []
        here = transit_engine.get_current_sign_residency(planet)
        if here:
            stays.append(here)
        stays += transit_engine._get_rashi_transits(planet, count=3)
        for s in stays:
            upcoming.append({
                "id": f"T{len(upcoming) + 1}", "planet": planet, "sign": s["to_rashi"],
                "start": s["entering_date"], "end": s["exit_date"],
                "house_from_lagna": house_of_sign(lagna, s["to_rashi"]),
                "house_from_moon": house_of_sign(moon_sign, s["to_rashi"]),
            })
    return {"current": current, "stays": upcoming}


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


def build_facts(birth: dict, topic: str, today: date | None = None) -> dict:
    """birth: {dob: YYYY-MM-DD, tob: HH:MM, lat, lng}. Raises BirthTimezoneError on bad birth data."""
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

    houses = []
    for h in range(1, 13):
        lord = SIGN_LORDS[house_sign(lagna, h)]
        houses.append({
            "house": h, "sign": house_sign(lagna, h), "lord": lord, "lord_in_house": by_name[lord]["house"],
            "occupants": [r["name"] for r in rows if r["house"] == h],
            "aspected_by": [r["name"] for r in rows if h in r["aspects_houses"]],
        })

    varga_names = ["D1", "D9"] + [v for v in spec["vargas"] if v != "D9"]
    yogas = [y["heading"].split(" is present")[0] for y in kundali["yogas"].values()
             if isinstance(y, dict) and y.get("is_active") is True and y.get("heading")]
    sadhesati = kundali["yogas"].get("sadhesati") or {}
    dob = _d(birth["dob"])
    return {
        "today": today.isoformat(),
        "age": today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day)),
        "topic": topic, "focus_houses": spec["houses"], "karakas": spec["karakas"],
        "lagna": {"sign": lagna, "degree": asc["degree"], "nakshatra": asc["nakshatra"], "pada": asc["pada"]},
        "moon_sign": moon_sign,
        "planets": rows, "houses": houses,
        "vargas": [build_varga(planets, v) for v in varga_names],
        "yogas": yogas,
        "sadhesati": {"status": sadhesati.get("status"), "phase": sadhesati.get("phase")},
        "dasha": _dasha(kundali["dasha_summary"]["mahadashas"], today),
        "transits": _transits(lagna, moon_sign),
        "time_sensitivity": birth_time_sensitivity(birth["dob"], birth["tob"], lat, lng, varga_names),
    }


def known_periods(facts: dict) -> dict:
    """id -> {label, start, end} for every dated period in the facts."""
    out = {}
    for r in facts["dasha"]["antardashas"]:
        out[r["id"]] = {"label": f"{r['mahadasha']} / {r['antardasha']}", "start": r["start"], "end": r["end"]}
    for r in facts["dasha"]["pratyantars"]:
        out[r["id"]] = {"label": f"{r['mahadasha']} / {r['antardasha']} / {r['pratyantar']}",
                        "start": r["start"], "end": r["end"]}
    for r in facts["transits"]["stays"]:
        out[r["id"]] = {"label": f"{r['planet']} in {r['sign']}", "start": r["start"], "end": r["end"]}
    return out
