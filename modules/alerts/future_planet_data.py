# modules/alerts/future_planet_data.py

"""
Future Planet Data -- Phase 3's day-parameterized generalization of
planet_data.py's "today only" snapshot builder. Computes the same
PlanetSnapshot shape for ANY given day (today, tomorrow, or several days
ahead), which the Planning Window layer needs to simulate the next N
days rather than just this instant.

Does not modify planet_data.py or anything else in Phase 1/2 -- it
REUSES planet_data.py's own `_snapshot_for()` (unchanged) by feeding it
a `positions` dict computed for an arbitrary day instead of "now". That
positions dict comes from transit_engine.positions_at(), the same function
`get_current_positions()` uses, just for a different moment than "right
now". No new astrology calculation is introduced.
"""

from __future__ import annotations

import datetime
from typing import Dict

from transit_engine import _to_julday_utc, positions_at

from modules.alerts.event_models import PlanetSnapshot
from modules.alerts.planet_data import TRACKED_PLANETS, _snapshot_for


def _positions_on_day(day_ist: datetime.datetime) -> Dict[str, Dict]:
    """Same computation as transit_engine.get_current_positions(), for
    an arbitrary `day_ist` instead of "now" -- Sun/Moon/Mercury/Venus/
    Mars/Jupiter/Saturn/Rahu/Ketu's sidereal sign, degree, and motion on
    that day."""
    return positions_at(_to_julday_utc(day_ist))


def build_planet_snapshots_for_day(lagna_sign: str, day_ist: datetime.datetime) -> Dict[str, PlanetSnapshot]:
    """Same return shape as planet_data.build_planet_snapshots(), for
    `day_ist` instead of the current moment. `day_ist` should be
    midnight IST for the target day (see planning_window_engine.py) --
    the Planning Window works at daily granularity, not intraday."""
    positions = _positions_on_day(day_ist)
    return {
        planet: _snapshot_for(planet, lagna_sign, positions)
        for planet in TRACKED_PLANETS
    }
