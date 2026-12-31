"""Positions of the grahas, Lahiri ayanamsa, Lagna, moonrise and moonset.

The one place where the backend asks "where is the planet". Everything else (kundali, panchang,
transits, festivals) calls the functions below and never an ephemeris library directly.

Sources, all public, written here from the published formulas:
  * Sun, Moon and planets: Astronomy Engine by Don Cross (MIT licence, see THIRD_PARTY_NOTICES.md).
  * Precession: general precession in longitude, IAU 2006 (Capitaine, Wallace, Chapront 2003).
  * Lahiri ayanamsa: the Indian Astronomical Ephemeris definition, 23 deg 15' 00.658" on
    21 March 1956, 0h, carried to other dates by that precession.
  * Nutation: the four main terms in Meeus, Astronomical Algorithms, chapter 22 (within 0.5").
  * Rahu: mean lunar node, Meeus chapter 47. The site uses the mean node, not the true node.
  * Clock time to Terrestrial Time: the IERS list of leap seconds from 1972 on.

Two conventions are in use on the site, and both are kept as they were:
  * sidereal_longitude(): free of nutation; kundali, dasha, panchang, sankranti, festivals.
  * tropical_longitude() - ayanamsa(): keeps nutation (up to 17"); transits.

Everything here is a pure function of its arguments, so it is safe on any thread.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from functools import lru_cache
from typing import Optional, Tuple

import astronomy

SUN, MOON, MERCURY, VENUS, MARS, JUPITER, SATURN, RAHU = (
    "Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Rahu")
URANUS, NEPTUNE, PLUTO = "Uranus", "Neptune", "Pluto"    # only the western app (Zodory) asks for these

EPHEMERIS_NAME = "astronomy_engine"

_BODIES = {
    SUN: astronomy.Body.Sun, MOON: astronomy.Body.Moon, MERCURY: astronomy.Body.Mercury,
    VENUS: astronomy.Body.Venus, MARS: astronomy.Body.Mars, JUPITER: astronomy.Body.Jupiter,
    SATURN: astronomy.Body.Saturn, URANUS: astronomy.Body.Uranus, NEPTUNE: astronomy.Body.Neptune,
    PLUTO: astronomy.Body.Pluto,
}
_J2000 = 2451545.0
_CENTURY = 36525.0
_LAHIRI_EPOCH = 2435553.5                     # 21 March 1956, 0h
_LAHIRI_AT_EPOCH = 23 + 15 / 60 + 0.658 / 3600  # degrees, measured from the true equinox
_CACHE = 20000


# ---------------------------------------------------------------- time

def julian_day(year: int, month: int, day: int, hours: float = 0.0) -> float:
    """Julian day of a Gregorian calendar date; `hours` are hours after midnight, UT."""
    a = (14 - month) // 12
    y, m = year + 4800 - a, month + 12 * a - 3
    number = day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    return number - 0.5 + hours / 24.0


# TT - UTC in seconds: 32.184 + the leap seconds in force from each date.
_LEAP_STEPS = [
    (1972, 1, 10), (1972, 7, 11), (1973, 1, 12), (1974, 1, 13), (1975, 1, 14), (1976, 1, 15), (1977, 1, 16),
    (1978, 1, 17), (1979, 1, 18), (1980, 1, 19), (1981, 7, 20), (1982, 7, 21), (1983, 7, 22), (1985, 7, 23),
    (1988, 1, 24), (1990, 1, 25), (1991, 1, 26), (1992, 7, 27), (1993, 7, 28), (1994, 7, 29), (1996, 1, 30),
    (1997, 7, 31), (1999, 1, 32), (2006, 1, 33), (2009, 1, 34), (2012, 7, 35), (2015, 7, 36), (2017, 1, 37),
]
_LEAP_DAYS = [julian_day(y, m, 1) for y, m, _ in _LEAP_STEPS]


def _terrestrial_days(jd: float) -> float:
    """Terrestrial Time in days since J2000."""
    step = bisect_right(_LEAP_DAYS, jd) - 1
    if step < 0:
        return astronomy.Time(jd - _J2000).tt    # before 1972: the library's own Delta T
    return jd - _J2000 + (32.184 + _LEAP_STEPS[step][2]) / 86400.0


def _time_at(tt: float) -> astronomy.Time:
    """The library's time object for a Terrestrial Time. Its own Time.FromTerrestrialTime() repeats
    until an error below float precision is reached, which can take thousands of rounds."""
    ut = tt
    for _ in range(3):
        ut = tt - astronomy.DeltaT_EspenakMeeus(ut) / 86400.0
    return astronomy.Time(ut)


# ---------------------------------------------------------------- equinox

def _precession(jd: float) -> float:
    """Degrees of general precession in longitude since J2000."""
    t = (jd - _J2000) / _CENTURY
    return (5028.796195 * t + 1.1054348 * t * t) / 3600.0


def _nutation(jd: float) -> float:
    """Nutation in longitude, degrees."""
    t = (jd - _J2000) / _CENTURY
    node = math.radians(125.04452 - 1934.136261 * t)
    sun = math.radians(280.4665 + 36000.7698 * t)
    moon = math.radians(218.3165 + 481267.8813 * t)
    return (-17.20 * math.sin(node) - 1.32 * math.sin(2 * sun) - 0.23 * math.sin(2 * moon)
            + 0.21 * math.sin(2 * node)) / 3600.0


_AYANAMSA_ZERO = _LAHIRI_AT_EPOCH - _nutation(_LAHIRI_EPOCH) - _precession(_LAHIRI_EPOCH)


def ayanamsa(jd: float) -> float:
    """Lahiri (Chitrapaksha) ayanamsa in degrees, from the mean equinox."""
    return _AYANAMSA_ZERO + _precession(jd)


# ---------------------------------------------------------------- longitudes

def _mean_node(jd: float) -> float:
    t = (jd - _J2000) / _CENTURY
    return 125.0445479 - 1934.1362891 * t + 0.0020754 * t * t + t ** 3 / 467441.0 - t ** 4 / 60616000.0


# A panchang asks for the Sun and Moon at hundreds of nearby moments. So the library is asked only
# at fixed points in time (kept in a cache), and the value between them comes from the curve
# through the eight nearest points. The curve is within 0.02" of a direct answer.
_POINTS = 8
_STEP_DAYS = {MOON: 0.25, MARS: 2.0, JUPITER: 4.0, SATURN: 4.0, URANUS: 4.0, NEPTUNE: 4.0, PLUTO: 4.0}
_WEIGHTS = [(-1) ** i * math.comb(_POINTS - 1, i) for i in range(_POINTS)]


@lru_cache(maxsize=_CACHE)
def _longitude_at_point(point: int, body: str) -> float:
    """Apparent longitude from the true equinox of date, straight from Astronomy Engine."""
    time = _time_at(point * _STEP_DAYS.get(body, 1.0))
    vector = astronomy.GeoVector(_BODIES[body], time, True)
    ecliptic = astronomy.RotateVector(astronomy.Rotation_EQJ_ECT(time), vector)
    return math.degrees(math.atan2(ecliptic.y, ecliptic.x))


def tropical_longitude(jd: float, body: str) -> float:
    """Apparent geocentric longitude from the true equinox of date, 0 to 360."""
    if body == RAHU:
        return (_mean_node(jd) + _nutation(jd)) % 360.0
    place = _terrestrial_days(jd) / _STEP_DAYS.get(body, 1.0)
    first = math.floor(place) - _POINTS // 2 + 1
    base = _longitude_at_point(first, body)
    top = bottom = 0.0
    for i, weight in enumerate(_WEIGHTS):    # barycentric Lagrange interpolation
        gap = place - first - i
        value = (_longitude_at_point(first + i, body) - base + 180.0) % 360.0 - 180.0
        if gap == 0.0:
            return (base + value) % 360.0
        top += weight / gap * value
        bottom += weight / gap
    return (base + top / bottom) % 360.0


def sidereal_longitude(jd: float, body: str) -> float:
    """Lahiri nirayana longitude, 0 to 360."""
    return (tropical_longitude(jd, body) - _nutation(jd) - ayanamsa(jd)) % 360.0


def daily_motion(jd: float, body: str) -> float:
    """Degrees per day; negative while the planet is vakri."""
    half = 0.02
    gap = tropical_longitude(jd + half, body) - tropical_longitude(jd - half, body)
    return ((gap + 180.0) % 360.0 - 180.0) / (2 * half)


def is_retrograde(jd: float, body: str) -> bool:
    if body in (SUN, MOON):
        return False
    return body == RAHU or daily_motion(jd, body) < 0


# ---------------------------------------------------------------- horizon

def tropical_ascendant(jd: float, latitude: float, longitude: float) -> float:
    """The degree of the ecliptic rising in the east."""
    time = astronomy.Time(jd - _J2000)
    pole = astronomy.RotateVector(astronomy.Rotation_ECT_EQD(time), astronomy.Vector(0.0, 1.0, 0.0, time))
    tilt = math.atan2(pole.z, pole.y)
    meridian = math.radians((astronomy.SiderealTime(time) * 15.0 + longitude) % 360.0)
    phi = math.radians(latitude)
    return math.degrees(math.atan2(
        math.cos(meridian),
        -(math.sin(meridian) * math.cos(tilt) + math.tan(phi) * math.sin(tilt)))) % 360.0


def tropical_houses(jd: float, latitude: float, longitude: float):
    """(rising, midheaven, twelve Placidus cusps) from the true equinox of date. The cusps are None
    where Placidus has no answer: near the poles some degrees never rise or set."""
    time = astronomy.Time(jd - _J2000)
    pole = astronomy.RotateVector(astronomy.Rotation_ECT_EQD(time), astronomy.Vector(0.0, 1.0, 0.0, time))
    tilt = math.atan2(pole.z, pole.y)
    meridian = (astronomy.SiderealTime(time) * 15.0 + longitude) % 360.0
    slope = math.tan(math.radians(latitude))

    def on_ecliptic(right_ascension):
        ra = math.radians(right_ascension)
        return math.degrees(math.atan2(math.sin(ra), math.cos(ra) * math.cos(tilt))) % 360.0

    rising = tropical_ascendant(jd, latitude, longitude)
    midheaven = on_ecliptic(meridian)
    if abs(latitude) >= 90 - math.degrees(tilt):
        return rising, midheaven, None
    found = {}
    # A cusp stands a third or two thirds of the way along its own path over (or under) the horizon.
    for house, offset, share in ((11, 30, 1 / 3), (12, 60, 2 / 3), (2, 120, 2 / 3), (3, 150, 1 / 3)):
        ra = meridian + offset
        for _ in range(60):
            degree = math.radians(on_ecliptic(ra))
            declination = math.asin(math.sin(tilt) * math.sin(degree))
            nxt = meridian + offset + share * math.degrees(math.asin(
                max(-1.0, min(1.0, math.tan(declination) * slope))))
            done, ra = abs(nxt - ra) < 1e-9, nxt
            if done:
                break
        found[house] = on_ecliptic(ra)
    found[1], found[10] = rising, midheaven
    for house in (10, 11, 12, 1, 2, 3):
        found[(house + 5) % 12 + 1] = (found[house] + 180.0) % 360.0
    return rising, midheaven, [found[h] for h in range(1, 13)]


def next_moonrise_and_moonset(jd: float, latitude: float, longitude: float) -> Tuple[Optional[float], Optional[float]]:
    """Julian days (UT) of the first moonrise and first moonset after `jd`; None when there is none
    in the next 28 hours. Upper edge of the disc, with normal refraction."""
    observer = astronomy.Observer(latitude, longitude, 0.0)
    start = astronomy.Time(jd - _J2000)
    found = []
    for direction in (astronomy.Direction.Rise, astronomy.Direction.Set):
        event = astronomy.SearchRiseSet(astronomy.Body.Moon, observer, direction, start, 28 / 24)
        found.append(event.ut + _J2000 if event else None)
    return found[0], found[1]
