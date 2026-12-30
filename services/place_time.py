# services/place_time.py
"""Which clock a place runs on.

The Panchang, Muhurat and vrat engines work in India time inside. For a place
outside India they need its own calendar day (sunrise of ITS date) and must
show times on ITS clock. place_tz() answers that from the coordinates, so an
app that sends only latitude/longitude gets local times.
"""

import re
from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

INDIA = "Asia/Kolkata"
IST = ZoneInfo(INDIA)


@lru_cache(maxsize=4096)
def _place_tz(lat, lon):
    from services.birth_timezone_resolver import BirthTimezoneError, resolve_birth_timezone

    try:
        name = resolve_birth_timezone(lat, lon)
        ZoneInfo(name)
    except (BirthTimezoneError, KeyError, ValueError, OSError):
        return None
    return None if name in (INDIA, "Asia/Calcutta") else name


def place_tz(lat, lon):
    """IANA zone of the place, or None for India (the engines' default path)
    and for coordinates no zone is known for."""
    try:
        return _place_tz(round(float(lat), 3), round(float(lon), 3))
    except (TypeError, ValueError, OverflowError):
        return None


def zone(tz):
    return ZoneInfo(tz) if tz else IST


def to_place(dt_ist, tz):
    """A naive India-time instant as an aware datetime on the place's clock."""
    return dt_ist.replace(tzinfo=IST).astimezone(zone(tz))


def today_at(lat, lon) -> date:
    return datetime.now(zone(place_tz(lat, lon))).date()


_IST_ISO = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?\+05:30")


def localise_ist(value, tz):
    """A copy of a JSON-like value with every "...+05:30" time put on tz's clock."""
    if isinstance(value, dict):
        return {k: localise_ist(v, tz) for k, v in value.items()}
    if isinstance(value, list):
        return [localise_ist(v, tz) for v in value]
    if isinstance(value, str) and _IST_ISO.fullmatch(value):
        return datetime.fromisoformat(value).astimezone(zone(tz)).isoformat(timespec="seconds")
    return value
