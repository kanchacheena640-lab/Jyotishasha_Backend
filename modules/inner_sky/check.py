"""Inner Sky check: 3 to 6 dated statements about the user, chosen by rules. No AI.

A main card needs two signals of the chart together, a supporting card one. The rarer a card
is among people, the earlier it is taken, so that the check says what is special about this
chart. The same chart on the same day always gives the same cards.

Card texts are in cards.json (English and Hindi); the rules are here. Words used in the rules:
  linked   the planet sits in the house or rules it
  acting   a transiting planet is in the house or aspects it (Rahu and Ketu: in it only)
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional

import swisseph as swe

from lahiri_mode import ensure_lahiri_mode
from modules.dasha_phase.evidence import ASPECTS, Chart, periods
from modules.payments.baby_kundali_evidence import PLANETS_HI, SIGNS, SIGNS_HI

MIN_CARDS, MAX_CARDS, MAX_SUPPORTING, MAX_PER_PATH, MAX_PER_GROUP = 3, 6, 2, 2, 2
MIN_AGE = 18

with open(os.path.join(os.path.dirname(__file__), "cards.json"), encoding="utf-8") as f:
    _CONTENT = json.load(f)
CARDS: Dict[str, dict] = {c["id"]: c for c in _CONTENT["cards"]}
VERSION = _CONTENT["version"]

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
ORD_EN = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
          "eleventh", "twelfth"]
ORD_HI = ["", "पहले", "दूसरे", "तीसरे", "चौथे", "पाँचवें", "छठे", "सातवें", "आठवें", "नौवें", "दसवें", "ग्यारहवें", "बारहवें"]


class InnerSkyError(Exception):
    pass


def month(d: date) -> tuple:
    return f"{MONTHS_EN[d.month - 1]} {d.year}", f"{MONTHS_HI[d.month - 1]} {d.year}"


class Sky:
    """Planets on any day at noon in India, sidereal (Lahiri)."""

    _IDS = {"Saturn": swe.SATURN, "Jupiter": swe.JUPITER, "Rahu": swe.MEAN_NODE, "Mars": swe.MARS, "Venus": swe.VENUS,
            "Sun": swe.SUN, "Moon": swe.MOON, "Mercury": swe.MERCURY}

    def __init__(self):
        self._seen: Dict[tuple, float] = {}

    def longitude(self, planet: str, day: date) -> float:
        if planet == "Ketu":
            return (self.longitude("Rahu", day) + 180) % 360
        key = (planet, day)
        if key not in self._seen:
            ensure_lahiri_mode()
            jd = swe.julday(day.year, day.month, day.day, 6.5)  # noon in India
            self._seen[key] = swe.calc_ut(jd, self._IDS[planet], swe.FLG_SIDEREAL | swe.FLG_SWIEPH)[0][0]
        return self._seen[key]

    def sign(self, planet: str, day: date) -> int:
        return int(self.longitude(planet, day) // 30)


class Facts:
    def __init__(self, kundali: dict, born: date, today: date, sky: Optional[Sky] = None):
        self.chart = Chart(kundali)
        self.today, self.sky = today, sky or Sky()
        self.age = (today - born).days / 365.25
        self.longitude = {
            p["name"]: float(p["longitude"])
            for p in kundali.get("Planets") or kundali.get("planets") or [] if p.get("longitude") is not None
        }
        self.lagna, self.moon = self.chart.lagna, self.chart.planets["Moon"]["sign"]
        rows = periods(kundali)
        i = next((n for n, p in enumerate(rows) if p["start"] <= today < p["end"]), None)
        if i is None:
            raise InnerSkyError(f"No antardasha runs on {today.isoformat()}.")
        self.now, self.before = rows[i], rows[i - 1] if i else None
        first = i
        while first and rows[first - 1]["maha"] == self.now["maha"]:
            first -= 1
        self.maha_start = rows[first]["start"]
        self.maha_before = rows[first - 1]["maha"] if first else None

    # -- the birth chart --
    def linked(self, planet: str, house: int) -> bool:
        return self.chart.touches(planet, house) in ("sits", "rules")

    def tied(self, a: str, b: str) -> bool:
        """a and b are together, or a aspects b."""
        return self.chart.touches(a, self.chart.house(b)) == "sits" or self.aspects(a, b)

    def aspects(self, a: str, b: str) -> bool:
        gap = (self.chart.house(b) - self.chart.house(a)) % 12 + 1
        return gap in ASPECTS.get(a, (7,))

    # -- transits --
    def is_acting(self, planet: str, house: int, day: date, base: int, inside: bool = False) -> bool:
        gap = ((base + house - 1) % 12 - self.sky.sign(planet, day)) % 12 + 1
        if gap == 1:
            return True
        return not inside and planet in ("Saturn", "Jupiter") and gap in ASPECTS[planet]

    def acting_since(self, planet: str, house: int, base: int, inside: bool = False) -> Optional[date]:
        """When the running contact began; None when there is none today. A retrograde break of up to
        four months does not count as an end."""
        if not self.is_acting(planet, house, self.today, base, inside):
            return None
        first = day = self.today
        while (first - day).days <= 120 and (self.today - day).days < 1500:
            day -= timedelta(days=7)
            if self.is_acting(planet, house, day, base, inside):
                first = day
        return first

    def close_contact(self, planet: str, days: int) -> Optional[date]:
        """The day in the last `days` when transiting Saturn stood closest to a birth planet, within 2 degrees."""
        best = None
        for n in range(0, days, 5):
            day = self.today - timedelta(days=n)
            gap = abs((self.sky.longitude("Saturn", day) - self.longitude[planet] + 180) % 360 - 180)
            if gap <= 2 and (best is None or gap < best[0]):
                best = (gap, day)
        return best and best[1]

    def sade_sati(self) -> Optional[tuple]:
        """(phase 1 to 3, since when)."""
        phase = {11: 1, 0: 2, 1: 3}.get((self.sky.sign("Saturn", self.today) - self.moon) % 12)
        return phase and (phase, self.acting_since("Saturn", {1: 12, 2: 1, 3: 2}[phase], self.moon, True))


def _why(en: str, hi: str, **kw) -> tuple:
    """kw values are (English, Hindi) pairs."""
    en = en.format(**{k: v[0] for k, v in kw.items()}).replace("your birth the ", "your birth ")
    return en[0].upper() + en[1:].replace(". the ", ". The "), hi.format(**{k: v[1] for k, v in kw.items()})


def _planet(name: str) -> tuple:
    return f"the {name}" if name in ("Sun", "Moon") else name, PLANETS_HI[name]


def _house(n: int) -> tuple:
    return ORD_EN[n], ORD_HI[n]


NODES = ("Rahu and Ketu", "राहु-केतु")


def find(f: Facts, base: Optional[int] = None) -> Dict[str, dict]:
    """Every card that holds for this chart today: id -> {w, f, t, why}. `base` is the sign that transit
    houses are counted from (rising sign unless given)."""
    base = f.lagna if base is None else base
    c, now, lord, out = f.chart, f.now, f.now["antar"], {}

    def add(card: str, why: tuple, w: Optional[date] = None, a: Optional[date] = None, b: Optional[date] = None):
        out[card] = {"w": w, "f": a, "t": b, "why": why}

    # Birth chart
    def birth(card, holds, p1, p2, p3):
        if holds:
            add(card, _why("At your birth, {a} and {b} were linked, and {c} was in your {h} house.",
                           "जन्म के समय {a} और {b} का संबंध था, और {c} आपके {h} भाव में था।",
                           a=_planet(p1), b=_planet(p2), c=_planet(p3), h=_house(c.house(p3))))

    at = c.house
    birth("N1", f.tied("Saturn", "Moon") and at("Moon") in (1, 4, 8, 12), "Saturn", "Moon", "Moon")
    birth("N2", at("Mars") in (1, 3, 10) and f.tied("Mars", "Mercury"), "Mars", "Mercury", "Mars")
    light = next((p for p in ("Sun", "Moon") if f.tied("Saturn", p)), None)
    birth("N3", at("Saturn") in (1, 4, 10) and light, "Saturn", light, "Saturn")
    birth("N4", at("Jupiter") in (1, 4, 7, 10) and f.tied("Jupiter", "Moon"), "Jupiter", "Moon", "Jupiter")
    birth("N5", at("Mercury") in (1, 3, 5, 10) and f.tied("Jupiter", "Mercury")
          and not f.aspects("Saturn", "Mercury"), "Jupiter", "Mercury", "Mercury")
    if at("Venus") in (2, 4, 12) and at("Moon") in (2, 4, 7, 12):
        add("N6", _why("At your birth, Venus was in your {a} house and the Moon in your {b} house.",
                       "जन्म के समय शुक्र आपके {a} भाव में और चंद्र {b} भाव में था।",
                       a=_house(at("Venus")), b=_house(at("Moon"))))
    birth("N7", at("Rahu") in (1, 3, 10, 11) and f.tied("Mars", "Rahu"), "Mars", "Rahu", "Rahu")

    # What is over
    if f.maha_before and (f.today - f.maha_start).days <= 3 * 365 and any(
            f.linked(now["maha"], h) for h in (1, 4, 7, 10)):
        add("B1", _change(("Mahadasha", "महादशा"), f.maha_before, now["maha"], f.maha_start), w=f.maha_start)
    past = f.before
    if past and past["start"].year >= 1900:
        mid = past["start"] + (past["end"] - past["start"]) / 2
        for card, choices, min_age in (
            ("B2", ((10, ("Saturn", "Jupiter")),), 18), ("B3", ((7, ("Saturn", "Jupiter")),), 20),
            ("B4", ((4, ("Saturn", "Jupiter")),), 18),
            ("B5", ((12, ("Saturn", "Jupiter")), (9, ("Jupiter",))), 18),
            ("B6", ((2, ("Saturn", "Jupiter")), (11, ("Saturn",))), 18),
        ):
            hit = next(((h, p) for h, ps in choices for p in ps
                        if f.linked(past["antar"], h) and f.is_acting(p, h, mid, base)), None)
            if hit and f.age >= min_age:
                add(card, _why("From {a} to {b}, {p}’s sub-period was running. It is linked to your {h} house, and {t} "
                               "was acting there too.",
                               "{a} से {b} तक {p} की अंतर्दशा थी। वो आपके {h} भाव से जुड़ी है, और तब {t} का असर भी वहीं था।",
                               a=month(past["start"]), b=month(past["end"]), p=_planet(past["antar"]),
                               h=_house(hit[0]), t=_planet(hit[1])), a=past["start"], b=past["end"])
    for card, planet, days in (("B7", "Saturn", 913), ("L7", "Venus", 365), ("K7", "Sun", 365), ("G3", "Moon", 365)):
        day = f.close_contact(planet, days)
        if day:
            add(card, _why("Around {w}, transiting Saturn came within 2 degrees of your birth {p}.",
                           "{w} के आसपास गोचर का शनि आपके जन्म के {p} से 2 अंश के भीतर आया।",
                           w=month(day), p=_planet(planet)), w=day)

    # What is running: the antardasha and a transit meet in one house
    for card, choices in (
        ("L1", ((7, ("Jupiter",)),)), ("L2", ((7, ("Saturn",)),)), ("L4", ((5, ("Jupiter",)),)),
        ("L5", ((5, ("Saturn",)),)), ("K1", ((10, ("Saturn",)),)), ("K2", ((10, ("Jupiter",)),)),
        ("K3", ((6, ("Saturn", "Rahu", "Ketu")),)), ("K5", ((9, ("Jupiter",)), (12, ("Rahu",)))),
        ("K6", ((3, ("Jupiter", "Saturn")),)), ("P1", ((2, ("Saturn",)),)), ("P2", ((11, ("Jupiter",)),)),
        ("P3", ((12, ("Saturn", "Rahu")),)), ("P4", ((8, ("Saturn",)),)), ("P5", ((2, ("Jupiter",)),)),
        ("P6", ((11, ("Saturn",)),)), ("G1", ((4, ("Saturn",)),)), ("G2", ((4, ("Jupiter",)),)),
        ("G5", ((1, ("Saturn",)),)),
    ):
        if card in ("L1", "L2") and f.age < 21:
            continue
        for h, planets in choices:
            since = next(((p, s) for p in planets if (s := f.acting_since(p, h, base))), None)
            if f.linked(lord, h) and since and card not in out:
                add(card, _why("{p}’s sub-period began in {w} and is linked to your {h} house. {t} is also acting on "
                               "that house now.",
                               "{p} की अंतर्दशा {w} में शुरू हुई और आपके {h} भाव से जुड़ी है। गोचर में {t} का असर भी अभी इसी भाव पर है।",
                               p=_planet(lord), w=month(now["start"]), h=_house(h), t=_planet(since[0])),
                    w=max(now["start"], since[1]))

    def nodes_on(a: int, b: int) -> Optional[date]:
        return next((s for h in (a, b) if (s := f.acting_since("Rahu", h, base))), None)

    for card, pair, house in (("L3", (1, 7), 7), ("K4", (4, 10), 10)):
        since = nodes_on(*pair)
        if since and (lord in ("Rahu", "Ketu") or f.linked(lord, house)):
            add(card, _why("{n} have been acting on your {a} and {b} houses since {w}, and {p}’s sub-period is running.",
                           "{w} से {n} का असर आपके {a} और {b} भाव पर है, और अभी {p} की अंतर्दशा चल रही है।",
                           n=NODES, a=_house(pair[0]), b=_house(pair[1]), w=month(since), p=_planet(lord)),
                w=max(now["start"], since))

    def running(card, house, planet, since):
        add(card, _why("{p} has been acting on your {h} house since {w}.", "{w} से {p} का असर आपके {h} भाव पर है।",
                       p=_planet(planet), h=_house(house), w=month(since)), w=since)

    if lord == "Venus" and at("Venus") in (6, 8, 12):
        add("L6", _why("Venus’s sub-period began in {w}, and Venus is in your {h} house at birth.",
                       "शुक्र की अंतर्दशा {w} में शुरू हुई, और जन्म का शुक्र आपके {h} भाव में है।",
                       w=month(now["start"]), h=_house(at("Venus"))), w=now["start"])
    left = (now["end"] - f.today).days
    ends = _why("{p}’s sub-period ends around {t}.", "{p} की अंतर्दशा {t} के आसपास ख़त्म हो रही है।",
                p=_planet(lord), t=month(now["end"]))
    if left <= 120 and (f.linked(lord, 10) or f.linked(lord, 6)):
        add("K8", ends, b=now["end"])
    if left <= 90:
        add("S2", ends, b=now["end"])
    if f.before and (f.today - now["start"]).days <= 90:
        add("S1", _change(("Antardasha", "अंतर्दशा"), f.before["antar"], lord, now["start"]), w=now["start"])

    sade = f.sade_sati()
    if sade:
        phase, since = sade
        why = _why("Saturn is in {s}, and your Moon is in {m}. This is the {n} phase of Sade Sati.",
                   "शनि {s} राशि में हैं और आपका चंद्र {m} राशि में है। यह साढ़ेसाती का {n} चरण है।",
                   s=_sign(f.sky.sign("Saturn", f.today)), m=_sign(f.moon),
                   n=(ORD_EN[phase], ("पहला", "दूसरा", "तीसरा")[phase - 1]))
        add(("S3", "S4", "S5")[phase - 1], why, w=since)
        if lord in ("Moon", "Saturn", "Rahu", "Ketu"):
            add("G4", why, w=max(now["start"], since))

    for card, planet, houses in (("S6", "Jupiter", (2, 11)), ("S7", "Saturn", (3, 6)), ("S9", "Saturn", (2, 12))):
        for h in houses:
            since = f.acting_since(planet, h, base, inside=True)
            if since:
                running(card, h, planet, since)
    since = nodes_on(4, 10)
    if since:
        add("S8", _why("{n} have been acting on your fourth and tenth houses since {w}.",
                       "{w} से {n} का असर आपके चौथे और दसवें भाव पर है।", n=NODES, w=month(since)), w=since)
    for card, h in (("S10", 4), ("S11", 10), ("S12", 7)):
        if f.linked(lord, h):
            running(card, h, lord, now["start"])
    return out


def _sign(i: int) -> tuple:
    return SIGNS[i], SIGNS_HI[i]


def _change(level: tuple, a: str, b: str, w: date) -> tuple:
    return _why("Your {l} changed from {a} to {b} in {w}.", "{w} में आपकी {l} {a} से {b} में बदली।",
                l=level, a=_planet(a), b=_planet(b), w=month(w))


# Cards that would say nearly the same thing twice; only the first taken is shown.
_SAME = [
    {"S11", "K1", "K2"}, {"S10", "G1", "G2"}, {"S12", "L1", "L2"}, {"S6", "P2", "P5"}, {"S9", "P1", "P3"},
    {"S8", "K4"}, {"S1", "B1"}, {"S2", "K8"}, {"S3", "G4"}, {"S4", "G4"}, {"S5", "P1"}, {"S5", "S9"}, {"L4", "L5", "L6"},
    {"L1", "L2"}, {"K1", "K7"}, {"G1", "G2"}, {"P1", "P5"}, {"P2", "P6"}, {"S3", "S9"}, {"P3", "S3"}, {"G3", "G4"},
]


def _group(card: str) -> str:
    return {"N": "nature", "B": "past"}.get(card[0], "now")


def choose(found: Dict[str, dict]) -> List[str]:
    """Rarest first, balanced over the paths, then in the order they are shown."""
    taken: List[str] = []
    order = sorted(found, key=lambda i: (CARDS[i]["tier"] != "main", CARDS[i]["share_of_people"], i))
    for card in order:
        info = CARDS[card]
        if len(taken) == MAX_CARDS or any(card in s and s & set(taken) for s in _SAME):
            continue
        same_tier = [t for t in taken if CARDS[t]["tier"] == info["tier"]]
        if info["tier"] == "main":
            if sum(CARDS[t]["path"] == info["path"] for t in same_tier) >= MAX_PER_PATH:
                continue
            if _group(card) != "now" and sum(_group(t) == _group(card) for t in taken) >= MAX_PER_GROUP:
                continue
        elif len(same_tier) >= MAX_SUPPORTING:
            continue
        taken.append(card)
    rank = {"nature": 0, "past": 1, "now": 2}
    return sorted(taken, key=lambda i: rank[_group(i)])


def run_check(kundali: dict, born: date, today: date, sky: Optional[Sky] = None) -> dict:
    f = Facts(kundali, born, today, sky)
    if f.age < MIN_AGE:
        raise InnerSkyError("Inner Sky is for people of 18 years or more.")
    found = find(f)
    ids = choose(found)
    if len(ids) < MIN_CARDS:
        # Few signals from the rising sign: transits are also counted from the Moon sign.
        found = {**find(f, f.moon), **found}
        ids = choose(found)
    quiet = len(ids) < MIN_CARDS
    cards = []
    for i in [] if quiet else ids:
        hit = found[i]
        dates = {k: month(hit[k]) if hit[k] else ("", "") for k in ("w", "f", "t")}
        cards.append({
            "id": i, "path": CARDS[i]["path"], "group": _group(i),
            "text": {"en": CARDS[i]["en"].format(**{k: v[0] for k, v in dates.items()}),
                     "hi": CARDS[i]["hi"].format(**{k: v[1] for k, v in dates.items()})},
            "why": {"en": hit["why"][0], "hi": hit["why"][1]},
        })
    return {"version": VERSION, "quiet": quiet, "cards": cards,
            "phase": f"{f.now['maha']}-{f.now['antar']}-{f.now['start'].isoformat()}",
            "next_change": f.now["end"].isoformat()}
