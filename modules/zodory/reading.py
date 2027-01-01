"""Puts the chart maths and the short texts together for the app's pages. Pure functions."""

import math
from datetime import datetime, timedelta, timezone

import jyotish_sky as sky_maths
from modules.zodory import chart as maths
from modules.zodory import texts

MAIN_PHASES = ("New Moon", "First Quarter", "Full Moon", "Last Quarter")
BETWEEN = ("Waxing Crescent", "Waxing Gibbous", "Waning Gibbous", "Waning Crescent")
_HALF_DAY = {"Sun": 0.5, "Mercury": 0.7, "Venus": 0.6, "Mars": 0.33}  # degrees moved in half a day
_EASY = {"conjunction": 0, "trine": 1, "sextile": 1, "square": 2, "opposition": 2}


def _signs(chart, planet):
    return chart["uncertain_signs"].get(planet) or [chart["planets"][planet]["sign"]]


def big_three(chart):
    out = []
    for key, label, lines in (("Sun", "Sun sign", texts.SUN), ("Moon", "Moon sign", texts.MOON)):
        signs = _signs(chart, key)
        out.append({"key": key, "label": label, "signs": signs,
                    "text": lines[signs[0]] if len(signs) == 1 else
                    f"The {key} changed sign that day. Your birth time and place will show which one is yours."})
    rising = chart["houses"]["rising"]["sign"] if chart["houses"] else None
    out.append({"key": "Rising", "label": "Rising sign", "signs": [rising] if rising else [],
                "text": texts.RISING[rising] if rising else "Needs your birth time and place."})
    return out


def moon_phase(apart):
    """Name of the phase; `apart` is how far the Moon is ahead of the Sun. A main phase is named only
    on its own day (the Moon gains about 12 degrees a day)."""
    nearest = round(apart / 90)
    if abs(apart - nearest * 90) <= 6.5:
        return MAIN_PHASES[nearest % 4]
    return BETWEEN[int(apart // 90)]


def _house_from(chart, sign):
    """Whole-sign house of `sign`, counted from the Rising sign, or from the Sun sign when the birth
    time is unknown. None when even the Sun sign is unsure."""
    if chart["houses"]:
        first, base = chart["houses"]["rising"]["sign"], "Rising"
    elif "Sun" in chart["uncertain_signs"]:
        return None, None
    else:
        first, base = chart["planets"]["Sun"]["sign"], "Sun"
    return (maths.SIGNS.index(sign) - maths.SIGNS.index(first)) % 12 + 1, base


def today(chart, on, utc_offset=0):
    """The day `on` where the reader is; utc_offset is that clock's minutes ahead of UTC."""
    noon = datetime(on.year, on.month, on.day, 12, tzinfo=timezone.utc) - timedelta(minutes=utc_offset)
    jd = maths._jd(noon)
    sun, moon = maths.longitude("Sun", jd), maths.longitude("Moon", jd)
    apart = (moon - sun) % 360
    sign = maths.SIGNS[int(moon // 30)]
    house, base = _house_from(chart, sign)
    growing = apart < 180
    if house:
        title, line = texts.MOON_HOUSE[house][0 if growing else 1]
        nth = {1: "1st", 2: "2nd", 3: "3rd"}.get(house, f"{house}th")
        why = (f"The Moon is in {sign}, the {nth} house from your {base} sign: {texts.HOUSE[house]}. "
               f"It is {'growing' if growing else 'shrinking'}, a time to {'begin' if growing else 'let go'}.")
    else:
        # Neither Rising nor Sun sign is sure: the theme every sign shares with its natural house.
        theme = maths.SIGNS.index(sign) + 1
        title, line = texts.MOON_HOUSE[theme][0 if growing else 1]
        why = (f"The Moon is in {sign}, a sign about {texts.HOUSE[theme]}. "
               "Add your birth time and place for a line of your own.")

    natal = {k: v["longitude"] for k, v in chart["planets"].items()
             if k in texts.POINT and k not in chart["uncertain_signs"] and (k != "Moon" or chart["time_known"])}
    if chart["houses"]:
        natal["Rising"] = chart["houses"]["rising"]["longitude"]
        natal["Midheaven"] = chart["houses"]["midheaven"]["longitude"]
    sky = {p: maths.longitude(p, jd) for p in texts.SKY}
    # What is new today comes first: a quick planet exact today, then the Moon (it moves on within
    # hours, so it is another contact every day), then whatever else is close.
    hits = maths.aspects_between(sky, natal)
    x = (next((h for h in hits if h["orb"] <= _HALF_DAY.get(h["a"], -1)), None)
         or next((h for h in hits if h["a"] == "Moon" and h["orb"] <= 7.5), None)
         or next((h for h in hits if h["orb"] <= 2), None))
    focus = None
    if x:
        focus = {"planet": x["a"],
                 "title": f"{_the(x['a'])} "
                          f"{texts.SKY[x['a']][_EASY[x['type']]]} {texts.POINT[x['b']]}.",
                 "text": texts.TRY[x["type"]],
                 "why": f"{_the(x['a'])} in the sky today is in {x['type']} with "
                        f"your {_point(x['b'])}, {x['orb']:.1f}° from exact."}
    return {
        "date": on.isoformat(),
        "title": title, "text": line, "why": why,
        "moon": {"sign": sign, "phase": moon_phase(apart),
                 "lit": round((1 - math.cos(math.radians(apart))) * 50), "growing": growing},
        "focus": focus,
        # The Moon stays about two and a half days in a sign, so three tasks never repeat in a row.
        "task": {"text": texts.TASK[sign][on.toordinal() % 3], "why": f"The Moon is in {sign} today."},
        "retrograde": [p for p in ("Mercury", "Venus", "Mars") if sky_maths.is_retrograde(jd, p)],
    }


def _the(planet):
    return f"The {planet}" if planet in ("Sun", "Moon") else planet


def _point(name):
    return f"{name} sign" if name == "Rising" else name if name != "Midheaven" else "Midheaven (the career point)"


def year(season):
    y = season["year"]
    title, line = texts.YEAR[y["house"]]
    after = texts.YEAR[y["house"] % 12 + 1][0]
    return {**y, "title": title, "text": line, "next": after,
            "why": f"You are {season['age']}. Each year of life lights up one house of the chart in turn, "
                   f"and this is the turn of house {y['house']}: {texts.HOUSE[y['house']]}."}


def match_reading(result):
    pair = []
    for person in result["signs"]:
        pair.append(maths.ELEMENTS[maths.SIGNS.index(person["Sun"]) % 4])
    title, line = texts.ELEMENT_PAIR[tuple(sorted(pair))]
    scores = {k: v["score"] for k, v in result["sides"].items()}
    best, care = max(scores, key=scores.get), min(scores, key=scores.get)
    close = sorted((a for s in result["sides"].values() for a in s["aspects"]), key=lambda a: a["orb"])
    why = None
    if close:
        a = close[0]
        why = f"Your {a['a']} and their {a['b']} {texts.SYNASTRY[a['type']]}, only {a['orb']:.1f}° from exact."
    return {
        "title": title, "text": line, "why": why,
        "best": texts.SIDE_BEST[best],
        "care": texts.SIDE_CARE[care] if best != care else None,
        "score": result["score"],
        "sides": [{"key": k, "label": texts.SIDE[k], "score": v} for k, v in scores.items()],
        "signs": result["signs"], "time_known": result["time_known"],
        "note": "A Zodory score, for fun.",
    }
