"""Lal Kitab drishti (aspect) and soya (sleeping) rules. Pure functions, no I/O.

LOCKED (approved 14-12-2026):
  * Drishti is house -> houses it looks at, all 100%, with NO reverse symmetry.
  * A planet is sleeping (soya) if ALL houses it looks at are empty.
  * A house is sleeping if it is empty AND no planet looks at it.
  * Rahu and Ketu count as planets, both as occupants and as lookers.
  * Partial aspects (50% / 25%) are OFF in v1 behind LK_PARTIAL_ASPECTS and are
    never counted for soya, even when switched on (they are only reported).
"""
from __future__ import annotations

import os

LK_DRISHTI = {
    1: (7,), 2: (6,), 3: (9, 11), 4: (10,), 5: (9,), 6: (12,),
    7: (1,), 8: (2,), 9: (3, 5), 10: (4,), 11: (3,), 12: (6,),
}

# from-house -> {to-house: percent}. Reported only when the flag is on.
LK_PARTIAL = {1: {4: 50, 8: 25}, 4: {7: 50}}


def partial_aspects_enabled() -> bool:
    return os.getenv("LK_PARTIAL_ASPECTS", "0").strip().lower() in ("1", "true", "yes", "on")


def partial_aspects(occupied_houses) -> list:
    """[[from_house, to_house, percent], ...] for occupied from-houses (flag-gated by the caller)."""
    return [[src, dst, pct] for src, targets in sorted(LK_PARTIAL.items()) if src in occupied_houses
            for dst, pct in sorted(targets.items())]


def analyse(planet_houses: dict) -> dict:
    """planet_houses: {planet: house 1..12}. Returns structured, language-free facts.

    {"looks": {planet: [houses]}, "sleeping_planets": [planet...],
     "occupants": {house: [planet...]}, "looked_by": {house: [from_house...]},
     "sleeping_houses": [house...]}
    Planet lists keep the insertion order of planet_houses.
    """
    occupants = {h: [p for p, ph in planet_houses.items() if ph == h] for h in range(1, 13)}
    looks = {p: list(LK_DRISHTI[h]) for p, h in planet_houses.items()}
    sleeping_planets = [p for p, targets in looks.items() if all(not occupants[t] for t in targets)]
    looked_by = {h: sorted(src for src, targets in LK_DRISHTI.items() if occupants[src] and h in targets)
                 for h in range(1, 13)}
    sleeping_houses = [h for h in range(1, 13) if not occupants[h] and not looked_by[h]]
    return {
        "looks": looks,
        "sleeping_planets": sleeping_planets,
        "occupants": occupants,
        "looked_by": looked_by,
        "sleeping_houses": sleeping_houses,
    }
