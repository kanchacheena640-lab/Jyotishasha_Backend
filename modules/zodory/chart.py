# modules/western/chart.py
"""Western (tropical) chart maths for the Zodory app.

Everything here is tropical. The planets come from jyotish_sky, like everywhere
else in the backend; no ayanamsa is used.

A person may give only a birth date. Then nothing is guessed: Rising sign and
houses are left out, and a Sun or Moon that changes sign during the possible
hours comes back with both signs.
"""

from datetime import date, datetime, time, timedelta, timezone

import pytz

import jyotish_sky as sky
from services.birth_timezone_resolver import (
    BirthTimezoneError,
    resolve_birth_timezone,
    resolve_birth_utc_datetime,
)

SIGNS = ("Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra",
         "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces")
ELEMENTS = ("Fire", "Earth", "Air", "Water")
MODES = ("Cardinal", "Fixed", "Mutable")

BODIES = {name: name for name in (sky.SUN, sky.MOON, sky.MERCURY, sky.VENUS, sky.MARS, sky.JUPITER,
                                 sky.SATURN, sky.URANUS, sky.NEPTUNE, sky.PLUTO)}
BODIES["North Node"] = sky.RAHU  # the mean node

# Angle, widest orb. The Sun and Moon get 2 degrees more in a major aspect.
ASPECTS = (("conjunction", 0, 8), ("sextile", 60, 5), ("square", 90, 7),
           ("trine", 120, 7), ("opposition", 180, 8))
YEAR = 365.2422  # days of a tropical year; one day after birth = one such year of life

MIN_DATE, MAX_DATE = date(1900, 1, 1), date(2100, 12, 31)


class WesternInputError(ValueError):
    pass


def _jd(dt):
    dt = dt.astimezone(timezone.utc)
    return sky.julian_day(dt.year, dt.month, dt.day,
                          dt.hour + dt.minute / 60 + dt.second / 3600)


def _from_jd(jd):
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(days=jd - 2440587.5)


def longitude(body, jd):
    return sky.tropical_longitude(jd, BODIES[body])


def _place(lon):
    lon %= 360
    return {"longitude": round(lon, 4), "sign": SIGNS[int(lon // 30)], "degree": round(lon % 30, 2)}


def _gap(a, b):
    """Angle between two longitudes, 0..180."""
    return abs((a - b + 180) % 360 - 180)


def _house_of(lon, cusps):
    for i in range(12):
        width = (cusps[(i + 1) % 12] - cusps[i]) % 360
        if (lon - cusps[i]) % 360 < width:
            return i + 1
    return None


def parse_date(value, name="dob"):
    try:
        d = date.fromisoformat(str(value))
    except ValueError:
        raise WesternInputError(f"{name} must be YYYY-MM-DD") from None
    if not MIN_DATE <= d <= MAX_DATE:
        raise WesternInputError(f"{name} must be between 1900 and 2100")
    return d


def birth_moment(dob, tob=None, lat=None, lon=None):
    """{'at': UTC datetime, 'exact': bool, 'first', 'last'}: the birth instant,
    or the middle of the hours it can lie in when the time or place is unknown."""
    d = parse_date(dob)
    if (lat is None) != (lon is None):
        raise WesternInputError("send latitude and longitude together")
    try:
        if tob and lat is not None:
            at = resolve_birth_utc_datetime(d.isoformat(), tob, lat, lon)
            return {"at": at, "exact": True, "first": at, "last": at}
        if lat is not None:
            zone = pytz.timezone(resolve_birth_timezone(lat, lon))
            first = zone.localize(datetime.combine(d, time())).astimezone(timezone.utc)
            last = first + timedelta(hours=24)
        else:  # that date anywhere on earth
            midnight = datetime.combine(d, time(), tzinfo=timezone.utc)
            first, last = midnight - timedelta(hours=14), midnight + timedelta(hours=36)
    except BirthTimezoneError as exc:
        raise WesternInputError(str(exc)) from exc
    return {"at": first + (last - first) / 2, "exact": False, "first": first, "last": last}


def aspects_between(a, b=None):
    """Aspects inside chart `a`, or from every planet of `a` to those of `b`,
    closest first. Both are {name: longitude}."""
    same = b is None
    b = a if same else b
    names = list(a)
    found = []
    for i, p in enumerate(names):
        for q in (names[i + 1:] if same else b):
            gap = _gap(a[p], b[q])
            wide = 2 if {p, q} & {"Sun", "Moon"} else 0
            for kind, angle, orb in ASPECTS:
                off = abs(gap - angle)
                if off <= orb + (wide if kind != "sextile" else 0):
                    found.append({"a": p, "b": q, "type": kind, "orb": round(off, 2)})
                    break
    return sorted(found, key=lambda x: x["orb"])


def birth_chart(dob, tob=None, lat=None, lon=None):
    moment = birth_moment(dob, tob, lat, lon)
    jd = _jd(moment["at"])
    planets = {}
    for name, body in BODIES.items():
        planets[name] = {**_place(sky.tropical_longitude(jd, body)),
                         "retrograde": name != "North Node" and sky.is_retrograde(jd, body), "house": None}

    unsure = {}
    if not moment["exact"]:
        for name in ("Sun", "Moon"):
            ends = [_place(longitude(name, _jd(moment[k])))["sign"] for k in ("first", "last")]
            if ends[0] != ends[1]:
                unsure[name] = ends
        planets = {k: {**v, "degree": None} if k == "Moon" else v for k, v in planets.items()}

    houses = None
    if moment["exact"]:
        # Placidus has no answer near the poles; whole signs always have one.
        rising, midheaven, cusps = sky.tropical_houses(jd, float(lat), float(lon))
        system = "Placidus"
        if cusps is None:
            system = "Whole Sign"
            cusps = [(rising // 30 * 30 + 30 * i) % 360 for i in range(12)]
        for p in planets.values():
            p["house"] = _house_of(p["longitude"], cusps)
        houses = {"system": system, "cusps": [_place(c) for c in cusps],
                  "rising": _place(rising), "midheaven": _place(midheaven)}

    # The Moon moves too far in a day to be aspected without a birth time.
    lons = {k: v["longitude"] for k, v in planets.items()
            if k != "North Node" and (k != "Moon" or moment["exact"])}
    elements, modes = dict.fromkeys(ELEMENTS, 0), dict.fromkeys(MODES, 0)
    for name in lons:
        i = SIGNS.index(planets[name]["sign"])
        elements[ELEMENTS[i % 4]] += 1
        modes[MODES[i % 3]] += 1
    return {
        "zodiac": "tropical",
        "time_known": moment["exact"],
        "utc": moment["at"].isoformat(timespec="minutes") if moment["exact"] else None,
        "planets": planets,
        "houses": houses,
        "aspects": aspects_between(lons),
        "elements": elements,
        "modes": modes,
        "uncertain_signs": unsure,
    }


# ----------------------------------------------------------------------------
# The time someone is in
# ----------------------------------------------------------------------------
def _crossings(body, target, start, end, step):
    """Moments between two datetimes when `body` stands exactly on `target`."""
    def off(jd):
        return (longitude(body, jd) - target + 180) % 360 - 180

    hits, jd, last = [], _jd(start), _jd(end)
    before = off(jd)
    while jd < last:
        nxt = min(jd + step, last)
        after = off(nxt)
        if before * after <= 0 and abs(before - after) < 180:
            lo, hi, low = jd, nxt, before
            for _ in range(40):
                mid = (lo + hi) / 2
                if low * off(mid) <= 0:
                    hi = mid
                else:
                    lo, low = mid, off(mid)
            hits.append(_from_jd(hi))
        jd, before = nxt, after
    return hits


def old_enough(person, years, on):
    """Has this {dob} had that birthday by the date `on`?"""
    born = parse_date(person.get("dob"))
    return _birthday(born, born.year + years) <= on


def _birthday(dob, year):
    try:
        return dob.replace(year=year)
    except ValueError:  # 29 February
        return date(year, 3, 1)


def season(dob, on, tob=None, lat=None, lon=None):
    """The person's year on the date `on`: the house of the year (annual
    profection), the progressed Moon, the solar return, the Saturn returns and
    the slow planets now touching the birth chart."""
    born, on = parse_date(dob), parse_date(on, "date")
    if on < born:
        raise WesternInputError("date is before the birth")
    moment = birth_moment(dob, tob, lat, lon)
    chart = birth_chart(dob, tob, lat, lon)
    now = datetime.combine(on, time(12), tzinfo=timezone.utc)
    age = on.year - born.year - (on < _birthday(born, on.year))

    # The house of the year needs only the age; its sign needs the Rising sign too.
    first_day = _birthday(born, on.year - (on < _birthday(born, on.year)))
    year = {"house": age % 12 + 1, "sign": None, "from": first_day.isoformat(),
            "until": _birthday(born, first_day.year + 1).isoformat()}
    if chart["houses"]:
        rising = SIGNS.index(chart["houses"]["rising"]["sign"])
        year["sign"] = SIGNS[(rising + age) % 12]

    lived = (now - moment["at"]).total_seconds() / 86400
    moon = _place(longitude("Moon", _jd(moment["at"]) + lived / YEAR))

    sun = chart["planets"]["Sun"]["longitude"]
    around = datetime.combine(_birthday(born, on.year), time(), tzinfo=timezone.utc)
    returns = [_crossings("Sun", sun, around + timedelta(days=365 * k - 4), around + timedelta(days=365 * k + 4), 1)
               for k in (-1, 0, 1)]
    returns = [r[0] for r in returns if r]

    saturn = chart["planets"]["Saturn"]["longitude"]
    saturn_returns = []
    for n in (1, 2, 3):
        middle = moment["at"] + timedelta(days=n * 29.457 * YEAR)
        hits = _crossings("Saturn", saturn, middle - timedelta(days=700), middle + timedelta(days=700), 5)
        if hits:
            saturn_returns.append({"number": n, "dates": [h.date().isoformat() for h in hits]})

    slow = ("Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")
    natal = {k: v["longitude"] for k, v in chart["planets"].items()
             if k in ("Sun", "Moon", "Mercury", "Venus", "Mars") and (k != "Moon" or moment["exact"])}
    if chart["houses"]:
        natal["Rising"] = chart["houses"]["rising"]["longitude"]
        natal["Midheaven"] = chart["houses"]["midheaven"]["longitude"]
    touching = [x for x in aspects_between({p: longitude(p, _jd(now)) for p in slow}, natal) if x["orb"] <= 2]

    return {
        "date": on.isoformat(),
        "age": age,
        "year": year,
        # About 1 degree a month: without a birth time the sign can be off.
        "progressed_moon": {**moon, "approximate": not moment["exact"]},
        "solar_return": next((r.isoformat(timespec="minutes") for r in reversed(returns) if r <= now), None),
        "saturn_returns": saturn_returns,
        "transits": [{"planet": x["a"], "point": x["b"], "type": x["type"], "orb": x["orb"]} for x in touching],
    }


# ----------------------------------------------------------------------------
# Two people (Maitri)
# ----------------------------------------------------------------------------
# Which pairs speak for which side of a bond. Our own reading of standard
# synastry pairs, not a measured probability.
SIDES = {
    "heart": (("Sun", "Moon"), ("Moon", "Moon"), ("Moon", "Venus"), ("Sun", "Venus")),
    "talk": (("Mercury", "Mercury"), ("Mercury", "Sun"), ("Mercury", "Moon"), ("Mercury", "Venus")),
    "spark": (("Venus", "Mars"), ("Mars", "Mars"), ("Sun", "Mars"), ("Venus", "Venus"), ("Venus", "Pluto")),
    "lasting": (("Sun", "Saturn"), ("Moon", "Saturn"), ("Venus", "Saturn"), ("Sun", "Jupiter"), ("Sun", "Sun")),
}
_EASE = {"trine": 1.0, "sextile": 0.7, "conjunction": 0.9, "opposition": -0.2, "square": -0.7}
_HARD_TOGETHER = {frozenset(("Moon", "Saturn")), frozenset(("Venus", "Saturn")),
                  frozenset(("Sun", "Saturn")), frozenset(("Mars",))}


def _side_score(found):
    total = 0.0
    for x in found:
        ease = _EASE[x["type"]]
        if x["type"] == "conjunction" and frozenset((x["a"], x["b"])) in _HARD_TOGETHER:
            ease = -0.1
        total += ease * (1 - x["orb"] / 12)
    return round(min(95, max(25, 60 + 18 * total)))


def match(first, second, on=None):
    """`first` and `second` are {dob, tob?, lat?, lon?}. The order of the two never changes a score.
    With anyone under 18 on the date `on`, attraction is left out: it is a match of friends."""
    on = on or date.today()
    grown = old_enough(first, 18, on) and old_enough(second, 18, on)
    charts = [birth_chart(p.get("dob"), p.get("tob"), p.get("lat"), p.get("lon")) for p in (first, second)]
    lons = [{k: v["longitude"] for k, v in c["planets"].items()
             if k != "North Node" and (k != "Moon" or c["time_known"])} for c in charts]
    found = aspects_between(*lons)
    sides = {}
    for side, pairs in SIDES.items():
        if side == "spark" and not grown:
            continue
        wanted = {frozenset(p) for p in pairs}
        own = [x for x in found if frozenset((x["a"], x["b"])) in wanted]
        sides[side] = {"score": _side_score(own), "aspects": own}
    return {
        "time_known": [c["time_known"] for c in charts],
        "signs": [{"Sun": c["planets"]["Sun"]["sign"], "Moon": c["planets"]["Moon"]["sign"],
                   "Rising": c["houses"]["rising"]["sign"] if c["houses"] else None,
                   "uncertain": c["uncertain_signs"]} for c in charts],
        "score": round(sum(s["score"] for s in sides.values()) / len(sides)),
        "sides": sides,
    }
