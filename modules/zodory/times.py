"""When the slow planets touch a birth chart: the dates behind Prashna and the reports. Code finds them, never the AI."""

from datetime import date, datetime, time, timedelta, timezone

from modules.zodory import chart as maths

SLOW = ("Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")
ORB = 1.0
_ANGLES = {0: "conjunction", 60: "sextile", 90: "square", 120: "trine", 180: "opposition"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")


def mood(kind):
    return "together" if kind == "conjunction" else "easy" if kind in ("trine", "sextile") else "tense"


def month_part(day):
    return f"{'early' if day.day <= 10 else 'mid' if day.day <= 20 else 'late'} {MONTHS[day.month - 1]} {day.year}"


def natal_points(chart, names=("Sun", "Moon", "Mercury", "Venus", "Mars", "Rising", "Midheaven")):
    """Only what is sure: no Moon or angles without a birth time."""
    points = {k: v["longitude"] for k, v in chart["planets"].items()
              if k in names and (k != "Moon" or chart["time_known"])}
    if chart["houses"]:
        for key in ("Rising", "Midheaven"):
            if key in names:
                points[key] = chart["houses"][key.lower()]["longitude"]
    return points


def windows(points, start, end, planets=SLOW, orb=ORB):
    """[{planet, point, type, mood, from, to, peak}] between two dates, in order of time. `from` or `to`
    is the edge of the search when the contact goes on past it."""
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    found = []
    for planet in planets:
        sky = [maths.longitude(planet, maths._jd(datetime.combine(d, time(12), tzinfo=timezone.utc))) for d in days]
        for point, lon in points.items():
            run = None
            for i, at in enumerate([*sky, None]):
                hit = None
                if at is not None:
                    gap = maths._gap(at, lon)
                    hit = next(((kind, abs(gap - angle)) for angle, kind in _ANGLES.items() if abs(gap - angle) <= orb), None)
                if hit and run and run["type"] == hit[0]:
                    run["to"] = days[i]
                    if hit[1] < run["off"]:
                        run.update(off=hit[1], peak=days[i])
                    continue
                if run:
                    found.append(run)
                run = hit and {"planet": planet, "point": point, "type": hit[0], "mood": mood(hit[0]),
                               "from": days[i], "to": days[i], "peak": days[i], "off": hit[1]}
    return sorted(found, key=lambda w: (w["from"], w["peak"]))
