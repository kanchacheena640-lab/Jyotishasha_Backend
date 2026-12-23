"""Facts for the dasha phase report, all computed from the buyer's chart. No AI text.

The report covers ONE antardasha: the one running on the order date, or the next one when
30 days or less are left (that is when the app offers "your next phase").
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional

from modules.love.ashtakoot_love import ENEMY, FRIEND
from modules.payments.baby_kundali_evidence import (
    CHANDRA_BAD, CHANDRA_GOOD, SIGNS, TARA_BAD, TARA_GOOD, chandra_house, nakshatra_index, sign_index, tara_bal,
)
from services.neechbhang_rajyog import DEBILITATIONS, EXALTATIONS

PRODUCT_SLUG = "dasha_phase_report"
NEXT_PHASE_DAYS = 30

DASHA_YEARS = {"Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7, "Rahu": 18, "Jupiter": 16,
               "Saturn": 19, "Mercury": 17}
DASHA_ORDER = list(DASHA_YEARS)
SIGN_LORD = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn",
             "Saturn", "Jupiter"]
BENEFICS = {"Moon", "Mercury", "Jupiter", "Venus"}
ASPECTS = {"Mars": (4, 7, 8), "Jupiter": (5, 7, 9), "Saturn": (3, 7, 10)}
AREA_HOUSES = {"love": (7, 5), "work": (10, 6), "money": (11, 2), "health": (1,), "home": (4,)}
AREA_KARAKA = {"love": {"Venus"}, "work": {"Saturn", "Sun"}, "money": {"Jupiter"}, "health": {"Sun"}, "home": {"Moon"}}
GOOD_FROM_MOON = {"Jupiter": {2, 5, 7, 9, 11}, "Saturn": {3, 6, 11}}


class DashaPhaseError(Exception):
    pass


def _day(iso: str) -> date:
    return date.fromisoformat(str(iso)[:10])


def periods(kundali: dict) -> List[dict]:
    """All antardashas of the chart in order."""
    out = [
        {"maha": m["mahadasha"], "antar": a["planet"], "start": _day(a["start"]), "end": _day(a["end"])}
        for m in kundali.get("Mahadasha") or [] for a in m.get("antardashas") or []
    ]
    if not out:
        raise DashaPhaseError("No dasha periods in the kundali.")
    return sorted(out, key=lambda p: p["start"])


def pick_period(rows: List[dict], on: date) -> int:
    """Index of the phase the report is about for an order placed on `on`."""
    for i, p in enumerate(rows):
        if p["start"] <= on < p["end"]:
            return i + 1 if (p["end"] - on).days <= NEXT_PHASE_DAYS and i + 1 < len(rows) else i
    raise DashaPhaseError(f"No antardasha runs on {on.isoformat()}.")


def sub_periods(antar: str, start: date, end: date) -> List[dict]:
    """The nine pratyantardashas inside one antardasha, in Vimshottari proportion."""
    i0, days, out, done = DASHA_ORDER.index(antar), (end - start).days, [], 0
    for k in range(9):
        lord = DASHA_ORDER[(i0 + k) % 9]
        a = start + timedelta(days=round(days * done / 120))
        done += DASHA_YEARS[lord]
        out.append({"lord": lord, "start": a, "end": start + timedelta(days=round(days * done / 120))})
    return out


def dignity(planet: str, sign: int) -> int:
    """+1 exalted or own sign, -1 debilitated, 0 otherwise (always 0 for Rahu and Ketu)."""
    if planet in ("Rahu", "Ketu"):
        return 0
    if EXALTATIONS.get(planet) == SIGNS[sign] or SIGN_LORD[sign] == planet:
        return 1
    return -1 if DEBILITATIONS.get(planet) == SIGNS[sign] else 0


class Chart:
    def __init__(self, kundali: dict):
        self.lagna = sign_index(kundali["lagna_sign"])
        self.planets: Dict[str, dict] = {}
        for p in kundali.get("Planets") or kundali.get("planets") or []:
            name = str(p.get("name", ""))
            if name in DASHA_YEARS:
                self.planets[name] = {"sign": sign_index(p["sign"]), "nakshatra": nakshatra_index(p["nakshatra"])}
        missing = set(DASHA_YEARS) - set(self.planets)
        if missing:
            raise DashaPhaseError(f"Planets missing from the kundali: {sorted(missing)}")

    def house(self, planet: str) -> int:
        return (self.planets[planet]["sign"] - self.lagna) % 12 + 1

    def rules(self, planet: str) -> List[int]:
        return [h for h in range(1, 13) if SIGN_LORD[(self.lagna + h - 1) % 12] == planet]

    def lord(self, house: int) -> str:
        return SIGN_LORD[(self.lagna + house - 1) % 12]

    def touches(self, planet: str, house: int) -> Optional[str]:
        """How a planet reaches a house: 'sits', 'rules', 'aspects' or None."""
        at = self.house(planet)
        if at == house:
            return "sits"
        if house in self.rules(planet):
            return "rules"
        return "aspects" if (house - at) % 12 + 1 in ASPECTS.get(planet, (7,)) else None

    def view(self, planet: str) -> dict:
        at = self.house(planet)
        return {
            "planet": planet, "sign": self.planets[planet]["sign"], "house": at, "rules": self.rules(planet),
            "nakshatra": self.planets[planet]["nakshatra"], "dignity": dignity(planet, self.planets[planet]["sign"]),
            "with": [p for p in self.planets if p != planet and self.house(p) == at],
            "sign_lord": SIGN_LORD[self.planets[planet]["sign"]],
        }


def _friendly(a: str, b: str) -> int:
    if a == b or b in FRIEND.get(a, set()):
        return 1
    return -1 if b in ENEMY.get(a, set()) else 0


def quality(chart: Chart, maha: str, antar: str) -> int:
    """How easily the phase planet gives its results, -4..4."""
    at, rules = chart.house(antar), chart.rules(antar)
    score = dignity(antar, chart.planets[antar]["sign"])
    score += 1 if at in (1, 2, 4, 5, 7, 9, 10, 11) else -1 if at in (6, 8, 12) else 0
    if rules:
        score += 1 if set(rules) & {1, 5, 9, 10} else -1 if set(rules) <= {3, 6, 8, 12} else 0
    apart = (at - chart.house(maha)) % 12 + 1
    score += -1 if apart in (6, 8) else _friendly(maha, antar)
    return score


def _level(score: int) -> int:
    return 2 if score >= 2 else 1 if score >= 0 else 0


def area(chart: Chart, antar: str, q: int, name: str) -> dict:
    main = AREA_HOUSES[name][0]
    lord = chart.lord(main)
    lord_sign = chart.planets[lord]["sign"]
    touch = next((t for h in AREA_HOUSES[name] if (t := chart.touches(antar, h))), None)
    touched = next((h for h in AREA_HOUSES[name] if chart.touches(antar, h)), None)
    score = max(-1, min(1, q)) + dignity(lord, lord_sign)
    score += -1 if chart.house(lord) in (6, 8, 12) else 1 if chart.house(lord) in (1, 4, 5, 7, 9, 10, 11) else 0
    if touch or antar in AREA_KARAKA[name]:
        score += 1 if antar in BENEFICS or dignity(antar, chart.planets[antar]["sign"]) > 0 else -1
    return {"key": name, "level": _level(score), "house": main, "lord": lord, "lord_house": chart.house(lord),
            "lord_dignity": dignity(lord, lord_sign), "touch": touch, "touched": touched}


def _months(start: date, end: date) -> List[tuple]:
    out, d = [], start
    while d < end:
        last = date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])
        out.append((d, min(last, end - timedelta(days=1))))
        d = last + timedelta(days=1)
    return out


def _positions(d: date, fn: Callable, lat: float, lon: float) -> dict:
    return {str(p.get("name", "")): p for p in fn(d.isoformat(), "12:00", lat, lon) or []}


def _runs(days: List[date]) -> List[tuple]:
    """Consecutive days joined into (first, last)."""
    out: List[list] = []
    for d in days:
        if out and (d - out[-1][1]).days == 1:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [tuple(r) for r in out]


def build_dasha_phase_evidence(kundali: dict, lat: float, lon: float, on: date,
                               positions_fn: Optional[Callable] = None) -> dict:
    if positions_fn is None:
        from full_kundali_api import calculate_planet_positions as positions_fn  # noqa: PLC0415
    chart = Chart(kundali)
    rows = periods(kundali)
    i = pick_period(rows, on)
    p = rows[i]
    maha, antar = p["maha"], p["antar"]
    q = quality(chart, maha, antar)
    areas = [area(chart, antar, q, k) for k in AREA_HOUSES]
    subs = sub_periods(antar, p["start"], p["end"])
    moon = chart.planets["Moon"]

    # What is already over is of no use to the buyer.
    first = max(p["start"], on)
    steps, slow = [], {"Jupiter": [], "Saturn": []}
    for step in subs:
        if step["end"] <= first:
            continue
        months = []
        for a, b in _months(max(step["start"], first), step["end"]):
            good, care, d = [], [], a
            while d <= b:
                pos = _positions(d, positions_fn, lat, lon)
                tara = tara_bal(moon["nakshatra"], nakshatra_index(pos["Moon"]["nakshatra"]))
                chandra = chandra_house(moon["sign"], sign_index(pos["Moon"]["sign"]))
                if tara in TARA_GOOD and chandra in CHANDRA_GOOD:
                    good.append(d)
                elif tara in TARA_BAD and chandra in CHANDRA_BAD:
                    care.append(d)
                for name, seen in slow.items():
                    sign = sign_index(pos[name]["sign"])
                    if not seen or seen[-1]["sign"] != sign:
                        seen.append({"sign": sign, "from": d, "house": chandra_house(moon["sign"], sign)})
                d += timedelta(days=1)
            months.append({"from": a, "to": b, "good": _runs(good), "care": _runs(care)})
        steps.append({**step, "house": chart.house(step["lord"]), "months": months,
                      "level": _level(quality(chart, antar, step["lord"]))})

    nxt = rows[i + 1] if i + 1 < len(rows) else None
    return {
        "product": PRODUCT_SLUG, "on": on, "maha": maha, "antar": antar, "start": p["start"], "end": p["end"],
        "upcoming": p["start"] > on, "quality": 2 if q >= 2 else 1 if q >= 0 else 0,
        "lagna": chart.lagna, "moon": moon, "antar_view": chart.view(antar), "maha_view": chart.view(maha),
        "areas": areas,
        "steps": steps,
        "slow": {k: [{**x, "good": x["house"] in GOOD_FROM_MOON[k]} for x in v] for k, v in slow.items()},
        "next": nxt and {**nxt, "house": chart.house(nxt["antar"]), "quality": _level(quality(chart, nxt["maha"], nxt["antar"]))},
    }
