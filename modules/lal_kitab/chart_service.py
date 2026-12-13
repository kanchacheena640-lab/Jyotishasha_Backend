"""Lean Lal Kitab chart for the Lal Kitab Upay app (POST /api/lal-kitab/chart).

Pure functions. Reuses the locked evidence builder (modules.payments.lal_kitab_evidence)
and the lean ephemeris call (full_kundali_api.calculate_planet_positions); no rules are
copied here. Birth data is never logged, printed or persisted; the only memory of it is the
in-process LRU cache below (lost on restart).
"""
from __future__ import annotations

import copy
import functools

from modules.lal_kitab import drishti
from modules.payments.lal_kitab_evidence import (
    PLANET_UPAY, PLANETS, PLANETS_HI, build_lal_kitab_evidence, lk_house,
)

RESPONSE_VERSION = 1
NOON = "12:00"
CODES = {"Sun": "Su", "Moon": "Mo", "Mars": "Ma", "Mercury": "Me", "Jupiter": "Ju",
         "Venus": "Ve", "Saturn": "Sa", "Rahu": "Ra", "Ketu": "Ke"}
_DIGNITY = {"uchch": "u", "neech": "n", None: None}


def _positions(dob: str, tob: str, lat: float, lng: float) -> list:
    # Imported lazily: full_kundali_api pulls in the whole service layer.
    from full_kundali_api import calculate_planet_positions
    return calculate_planet_positions(dob, tob, lat, lng)


def _moon_ambiguous(dob: str, lat: float, lng: float, noon_house: int) -> bool:
    """True if the Moon's Lal Kitab house differs at 00:00 / 23:59 local vs noon."""
    for tob in ("00:00", "23:59"):
        moon = next(p for p in _positions(dob, tob, lat, lng) if p.get("name") == "Moon")
        if lk_house(moon) != noon_house:
            return True
    return False


@functools.lru_cache(maxsize=512)
def _core(dob: str, tob, lat: float, lng: float) -> dict:
    """Language-free chart facts. tob None => noon assumed. Cached; callers must not mutate."""
    assumed = tob is None
    positions = _positions(dob, NOON if assumed else tob, lat, lng)
    evidence = build_lal_kitab_evidence({"planets": positions})
    raw = {p.get("name"): p for p in positions}
    placements = {pl["planet"]: pl for pl in evidence["placements"]}
    houses = {name: placements[name]["house"] for name in PLANETS}
    facts = drishti.analyse(houses)
    return {
        "tob_assumed": assumed,
        "moon_amb": bool(assumed and _moon_ambiguous(dob, lat, lng, houses["Moon"])),
        "placements": placements,
        "retro": {n: (None if raw[n].get("retrograde") is None else int(bool(raw[n]["retrograde"])))
                  for n in PLANETS},
        "facts": facts,
        "weak": list(evidence["weak"]),
        "rin": evidence["rin"],
    }


# ---- short explanations (compact, honour lang) ----

def _join(nums, lang: str) -> str:
    nums = [str(n) for n in nums]
    word = "और" if lang == "hi" else "and"
    return nums[0] if len(nums) == 1 else ", ".join(nums[:-1]) + f" {word} " + nums[-1]


def _planet_sleep_text(planet: str, looks: list, lang: str) -> str:
    if lang == "hi":
        verb = "खाली है" if len(looks) == 1 else "खाली हैं"
        return f"{PLANETS_HI[planet]} सोया हुआ है क्योंकि घर {_join(looks, lang)} {verb}।"
    verb = "is" if len(looks) == 1 else "are"
    return f"{planet} is asleep because house {_join(looks, lang)} {verb} empty." if len(looks) == 1 \
        else f"{planet} is asleep because houses {_join(looks, lang)} {verb} empty."


def _house_sleep_text(house: int, lang: str) -> str:
    if lang == "hi":
        return f"घर {house} सोया हुआ है: यह खाली है और कोई ग्रह इसे नहीं देखता।"
    return f"House {house} is asleep: it is empty and no planet looks at it."


def render(core: dict, lang: str = "hi") -> dict:
    """Compact JSON-ready response in the requested language ("hi" | "en")."""
    lang = "en" if lang == "en" else "hi"
    facts = core["facts"]
    sleeping_planets = set(facts["sleeping_planets"])
    planets = []
    for name in PLANETS:
        pl = core["placements"][name]
        planets.append({
            "n": CODES[name], "h": pl["house"], "pk": int(pl["pakka"]), "d": _DIGNITY[pl["dignity"]],
            "sl": int(name in sleeping_planets), "lk": list(facts["looks"][name]), "r": core["retro"][name],
        })
    houses = [{"n": h, "p": [CODES[p] for p in facts["occupants"][h]],
               "sl": int(h in facts["sleeping_houses"]), "lb": list(facts["looked_by"][h])}
              for h in range(1, 13)]
    sleep = {
        "g": [CODES[p] for p in facts["sleeping_planets"]],
        "h": list(facts["sleeping_houses"]),
        "tg": {CODES[p]: _planet_sleep_text(p, facts["looks"][p], lang) for p in facts["sleeping_planets"]},
        "th": {str(h): _house_sleep_text(h, lang) for h in facts["sleeping_houses"]},
    }
    idx = 1 if lang == "hi" else 0
    hints = [p for p in PLANETS if p in core["weak"] or p in sleeping_planets]
    rin = [{"k": r["key"], "t": r["hi"] if lang == "hi" else r["en"],
            "by": [[CODES[b["planet"]], b["house"]] for b in r["by"]],
            "u": r["upay_hi"] if lang == "hi" else r["upay_en"]} for r in core["rin"]]
    out = {
        "ok": True, "v": RESPONSE_VERSION, "tob_assumed": core["tob_assumed"], "moon_amb": core["moon_amb"],
        "p": planets, "h": houses, "sleep": sleep, "weak": [CODES[p] for p in core["weak"]],
        "rin": rin, "up": {CODES[p]: PLANET_UPAY[p][idx] for p in hints},
    }
    if drishti.partial_aspects_enabled():
        out["pa"] = drishti.partial_aspects({h for h, ps in facts["occupants"].items() if ps})
    return copy.deepcopy(out)


def build_lk_chart(dob: str, tob, lat: float, lng: float, lang: str = "hi") -> dict:
    """dob "YYYY-MM-DD"; tob "HH:MM" or None (=> noon, flagged); lat/lng rounded to 2 decimals."""
    return render(_core(dob, tob, round(float(lat), 2), round(float(lng), 2)), lang)


def cache_clear() -> None:
    _core.cache_clear()
