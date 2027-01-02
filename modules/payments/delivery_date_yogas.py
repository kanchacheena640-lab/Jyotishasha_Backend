"""Raj yogas in the baby's chart at one moment, for the delivery date report. Facts only, no prediction.

Strict on purpose, so that the report never calls an ordinary moment a "rajyog":
- kendra_trikona: a kendra lord and a trikona lord (two planets) together in one house, in mutual aspect
  or in sign exchange. Neither is debilitated or in the 6th, 8th or 12th house.
- yogakaraka: one planet rules a kendra (4, 7, 10) and a trikona (5, 9) and sits in a kendra or trikona,
  not debilitated.
- mahapurush: Mars, Mercury, Jupiter, Venus or Saturn in its own or exaltation sign in a kendra.
Gajakesari is reported separately by delivery_date_evidence and is not counted as a rajyog here.
"""
from __future__ import annotations

from typing import Dict, List

from modules.payments.baby_kundali_evidence import sign_index

# Sign index (Aries = 0) -> lord
LORDS = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Saturn", "Jupiter"]
EXALTED = {"Sun": 0, "Moon": 1, "Mars": 9, "Mercury": 5, "Jupiter": 3, "Venus": 11, "Saturn": 6}
ASPECTS = {"Mars": (4, 7, 8), "Jupiter": (5, 7, 9), "Saturn": (3, 7, 10)}
MAHAPURUSH = {"Mars": "ruchaka", "Mercury": "bhadra", "Jupiter": "hamsa", "Venus": "malavya", "Saturn": "shasha"}
KENDRA, TRIKONA, DUSTHANA = (1, 4, 7, 10), (1, 5, 9), (6, 8, 12)


def _aspects(planet: str, from_house: int, to_house: int) -> bool:
    return (to_house - from_house) % 12 + 1 in ASPECTS.get(planet, (7,))


def rajyogas(pl: Dict[str, dict]) -> List[dict]:
    """`pl`: planet name -> position, with "Lagna". Houses are whole-sign houses from the lagna."""
    lagna = sign_index(pl["Lagna"]["sign"])
    lord = {h: LORDS[(lagna + h - 1) % 12] for h in range(1, 13)}
    sign = {p: sign_index(pl[p]["sign"]) for p in EXALTED}
    house = {p: (sign[p] - lagna) % 12 + 1 for p in EXALTED}

    def sound(p: str) -> bool:
        return sign[p] != (EXALTED[p] + 6) % 12 and house[p] not in DUSTHANA

    found: List[dict] = []
    for p, name in MAHAPURUSH.items():
        if house[p] in KENDRA and (sign[p] == EXALTED[p] or LORDS[sign[p]] == p):
            found.append({"kind": "mahapurush", "name": name, "planets": [p]})
    for p in EXALTED:
        owned = [h for h in lord if lord[h] == p]
        if (any(h in (4, 7, 10) for h in owned) and any(h in (5, 9) for h in owned)
                and sound(p) and house[p] in KENDRA + TRIKONA):
            found.append({"kind": "yogakaraka", "planets": [p]})
    seen = set()
    for k in KENDRA:
        for t in TRIKONA:
            a, b = lord[k], lord[t]
            pair = frozenset((a, b))
            if k == t or a == b or pair in seen or not (sound(a) and sound(b)):
                continue
            if (house[a] == house[b]
                    or (_aspects(a, house[a], house[b]) and _aspects(b, house[b], house[a]))
                    or (LORDS[sign[a]] == b and LORDS[sign[b]] == a)):
                seen.add(pair)
                found.append({"kind": "kendra_trikona", "planets": [a, b]})
    return found
