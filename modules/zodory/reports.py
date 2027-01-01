"""The three paid reports, put together from checked text blocks (report_texts/*.json) and the chart maths. No AI.

`block_keys` says which blocks each file must have; tools/zodory_texts_check.py checks a file against it.
"""

import json
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from itertools import combinations_with_replacement
from pathlib import Path

from modules.zodory import chart as maths
from modules.zodory import texts, times
from modules.zodory.chart import ELEMENTS, SIGNS, WesternInputError, birth_chart, match, old_enough, parse_date, season

FOLDER = Path(__file__).parent / "report_texts"
MOODS = ("together", "easy", "tense")
HOUSES = tuple(str(h) for h in range(1, 13))
ELEMENT_PAIRS = tuple("-".join(p) for p in combinations_with_replacement(ELEMENTS, 2))
LOVE_PLANETS = ("Moon", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")
LINK_PAIRS = tuple(sorted({"-".join(sorted(p)) for side in maths.SIDES.values() for p in side}))
YEAR = 2027
FOR_ADULTS = ("kama_report", "ardhanarishvara_report")

NAMES = {
    "kama_report": ("Kama", "Your love report"),
    "ardhanarishvara_report": ("Ardhanarishvara", "The two of you"),
    "samvatsara_2027": ("Samvatsara 2027", "Your 2027, month by month"),
}


def block_keys(product):
    """{group: {key: "text" | "list"}} of the product's file."""
    def group(keys, kind="text"):
        return {k: kind for k in keys}
    touch = [f"{p}.{m}" for p in times.SLOW for m in MOODS]
    if product == "kama_report":
        return {"venus": group(SIGNS), "mars": group(SIGNS), "moon": group(SIGNS), "partner": group(SIGNS),
                "venus_touch": group(f"{p}.{m}" for p in LOVE_PLANETS for m in MOODS),
                "love_time": group(touch), "try": group(SIGNS, "list")}
    if product == "ardhanarishvara_report":
        return {"sun_pair": group(ELEMENT_PAIRS), "venus_pair": group(ELEMENT_PAIRS), "argue": group(ELEMENT_PAIRS),
                "side": group(f"{s}.{b}" for s in maths.SIDES for b in ("high", "middle", "low")),
                "link": group(f"{p}.{m}" for p in LINK_PAIRS for m in MOODS),
                "ritual": group(ELEMENT_PAIRS, "list")}
    return {"theme": group(HOUSES), "jupiter": group(HOUSES), "saturn": group(HOUSES), "month": group(HOUSES),
            "touch": group(f"{p}.{point}.{m}" for p in times.SLOW for point in texts.POINT for m in ("easy", "tense")),
            "try": group(HOUSES, "list")}


def problems(product, data):
    """What is wrong with a text file, in words. Empty when it can be sold."""
    import re
    out = []
    bad = re.compile(r"—|\b(year ahead|guarantee|doom|curse|death|divorce|cancer (?:risk|cells)|disease|illness|will definitely|soulmate)", re.I)
    for group, keys in block_keys(product).items():
        have = data.get(group) if isinstance(data, dict) else None
        if not isinstance(have, dict):
            out.append(f"{group}: missing")
            continue
        out += [f"{group}.{k}: not asked for" for k in have if k not in keys]
        for key, kind in keys.items():
            value = have.get(key)
            parts = value if kind == "list" else [value]
            if kind == "list" and (not isinstance(value, list) or len(value) != 3):
                out.append(f"{group}.{key}: needs a list of 3")
            elif not all(isinstance(p, str) and len(p.split()) >= (6 if kind == "list" else 25) for p in parts):
                out.append(f"{group}.{key}: missing or too short")
            elif any(bad.search(p) for p in parts):
                out.append(f"{group}.{key}: has a word we do not use")
        seen = {}
        for key, value in have.items():
            text = json.dumps(value)
            if text in seen:
                out.append(f"{group}.{key}: same text as {seen[text]}")
            seen[text] = key
    return out


@lru_cache(maxsize=None)
def blocks(product):
    path = FOLDER / f"{product}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return None if problems(product, data) else data


def on_sale():
    return [p for p in NAMES if blocks(p)]


def _span(w):
    a, b = times.month_part(w["from"]), times.month_part(w["to"])
    return a if a == b else f"{a} to {b}"


def _section(title, *text, why=None, dates=None, items=None):
    return {"title": title, "dates": dates, "text": [t for t in text if t], "items": items or [], "why": why}


def _signs(chart, planet):
    return chart["uncertain_signs"].get(planet) or [chart["planets"][planet]["sign"]]


def _element(sign):
    return ELEMENTS[SIGNS.index(sign) % 4]


def _pair(a, b):
    return "-".join(sorted((_element(a), _element(b)), key=ELEMENTS.index))


# ---- Kama ----

def kama(person, on):
    b, chart = blocks("kama_report"), birth_chart(**person)
    venus, mars = chart["planets"]["Venus"]["sign"], chart["planets"]["Mars"]["sign"]
    out = [_section(f"How you love: Venus in {venus}", b["venus"][venus], why=f"Venus was in {venus} when you were born."),
           _section(f"What you go after: Mars in {mars}", b["mars"][mars], why=f"Mars was in {mars} when you were born.")]
    moons = _signs(chart, "Moon")
    for sign in moons:
        out.append(_section(f"What makes you feel safe: Moon in {sign}", b["moon"][sign],
                            why=f"The Moon was in {sign} when you were born." if len(moons) == 1 else
                            f"The Moon changed sign that day, from {moons[0]} to {moons[1]}. Read both: your birth time and "
                            "place will show which one is yours."))
    if chart["houses"]:
        sign = chart["houses"]["cusps"][6]["sign"]
        out.append(_section(f"Who you are drawn to: {sign}", b["partner"][sign],
                            why=f"Your seventh house, the one of partners, begins in {sign}."))
    touches = [a for a in chart["aspects"] if "Venus" in (a["a"], a["b"])
               and {a["a"], a["b"]} <= {"Venus", *LOVE_PLANETS}][:3]
    for a in touches:
        other = a["b"] if a["a"] == "Venus" else a["a"]
        out.append(_section(f"Venus and {other}", b["venus_touch"][f"{other}.{times.mood(a['type'])}"],
                            why=f"Your Venus and {other} are in {a['type']}, {a['orb']:.1f}° from exact."))
    points = times.natal_points(chart, ("Venus", "Mars", "Moon"))
    if chart["houses"]:
        points["partner point"] = (chart["houses"]["rising"]["longitude"] + 180) % 360
    seen, count = set(), 0
    for w in times.windows(points, on, on + timedelta(days=365)):
        key = f"{w['planet']}.{w['mood']}"
        if key in seen or count == 5:  # each text once; a planet that comes back keeps its first date
            continue
        seen.add(key)
        count += 1
        out.append(_section(f"{w['planet']} and your {w['point']}", b["love_time"][key], dates=_span(w),
                            why=f"{w['planet']} is in {w['type']} with your {w['point']} then."))
    out.append(_section("Three things to try", items=b["try"][venus]))
    return out


# ---- Ardhanarishvara ----

def ardhanarishvara(first, second):
    b, result = blocks("ardhanarishvara_report"), match(first, second)
    if "spark" not in result["sides"]:
        raise WesternInputError("Both people must be 18 or older.")
    charts = [birth_chart(**p) for p in (first, second)]
    signs = {p: [c["planets"][p]["sign"] for c in charts] for p in ("Sun", "Venus", "Mars")}
    out = []
    if not any("Sun" in c["uncertain_signs"] for c in charts):
        out.append(_section(f"The two of you: {signs['Sun'][0]} and {signs['Sun'][1]}", b["sun_pair"][_pair(*signs["Sun"])],
                            why=f"Your Sun is in {signs['Sun'][0]}, theirs in {signs['Sun'][1]}."))
    out.append(_section("How you show love to each other", b["venus_pair"][_pair(*signs["Venus"])],
                        why=f"Your Venus is in {signs['Venus'][0]}, theirs in {signs['Venus'][1]}."))
    for side, found in result["sides"].items():
        band = "high" if found["score"] >= 72 else "middle" if found["score"] >= 50 else "low"
        out.append(_section(texts.SIDE[side], b["side"][f"{side}.{band}"], why=f"Your {texts.SIDE[side].lower()} score is "
                            f"{found['score']} of 100."))
    links = sorted((a for s in result["sides"].values() for a in s["aspects"]), key=lambda a: a["orb"])
    seen = set()
    for a in links:
        key = f"{'-'.join(sorted((a['a'], a['b'])))}.{times.mood(a['type'])}"
        if key in seen or len(seen) == 5:
            continue
        seen.add(key)
        out.append(_section(f"Your {a['a']} and their {a['b']}", b["link"][key],
                            why=f"They are in {a['type']}, {a['orb']:.1f}° from exact."))
    out.append(_section("When you disagree", b["argue"][_pair(*signs["Mars"])],
                        why=f"Your Mars is in {signs['Mars'][0]}, theirs in {signs['Mars'][1]}."))
    out.append(_section("Three small rituals for two", items=b["ritual"][_pair(*signs["Venus"])]))
    return out


# ---- Samvatsara 2027 ----

def _sign_runs(planet):
    """[(sign, first day, last day)] of a planet in the year."""
    runs, day = [], date(YEAR, 1, 1)
    while day.year == YEAR:
        sign = SIGNS[int(maths.longitude(planet, _noon(day)) // 30)]
        if runs and runs[-1][0] == sign:
            runs[-1][2] = day
        else:
            runs.append([sign, day, day])
        day += timedelta(days=1)
    return runs


def _noon(day):
    return maths._jd(datetime.combine(day, time(12), tzinfo=timezone.utc))


def _moons():
    """{month: [(day, "New Moon" | "Full Moon", sign)]}: UTC days, so written as "around"."""
    out, start = {m: [] for m in range(1, 13)}, date(YEAR, 1, 1)

    def apart(d):
        jd = maths._jd(datetime.combine(d, time(), tzinfo=timezone.utc))
        return (maths.longitude("Moon", jd) - maths.longitude("Sun", jd)) % 360
    before = apart(start)
    for i in range((date(YEAR + 1, 1, 1) - start).days):
        day = start + timedelta(days=i)
        after = apart(day + timedelta(days=1))
        name = "New Moon" if after < before else "Full Moon" if before < 180 <= after else None
        if name:
            out[day.month].append((day, name, SIGNS[int(maths.longitude("Moon", _noon(day)) // 30)]))
        before = after
    return out


@lru_cache(maxsize=1)
def _year_sky():
    return {"Jupiter": _sign_runs("Jupiter"), "Saturn": _sign_runs("Saturn"), "moons": _moons(),
            "sun": {m: SIGNS[int(maths.longitude("Sun", _noon(date(YEAR, m, 12))) // 30)] for m in range(1, 13)}}


def samvatsara(person):
    b, chart, sky = blocks("samvatsara_2027"), birth_chart(**person), _year_sky()
    if chart["houses"]:
        base, first = "Rising sign", chart["houses"]["rising"]["sign"]
    elif "Sun" in chart["uncertain_signs"]:
        raise WesternInputError("The Sun changed sign on your birthday. Add your birth time and place for this report.")
    else:
        base, first = "Sun sign", chart["planets"]["Sun"]["sign"]

    def house(sign):
        return (SIGNS.index(sign) - SIGNS.index(first)) % 12 + 1

    out, homes = [], []
    for day in (f"{YEAR}-01-01", f"{YEAR}-12-31"):
        y = season(on=day, **person)["year"]
        if y["house"] not in homes:
            homes.append(y["house"])
            starts = date.fromisoformat(y["from"])
            when = None if starts.year < YEAR else f"From {times.MONTHS[starts.month - 1]} {starts.day}"
            out.append(_section(texts.YEAR[y["house"]][0], b["theme"][str(y["house"])], dates=when,
                                why=f"Each year of life lights up one house of the chart in turn. This is the turn of house "
                                    f"{y['house']}: {texts.HOUSE[y['house']]}."))
    for planet, title in (("Jupiter", "Where it grows"), ("Saturn", "Where it gets serious")):
        for sign, start, end in sky[planet]:
            if (end - start).days < 20:
                continue
            out.append(_section(f"{title}: {texts.HOUSE[house(sign)]}", b[planet.lower()][str(house(sign))],
                                dates=f"{times.MONTHS[start.month - 1]} to {times.MONTHS[end.month - 1]}",
                                why=f"{planet} is in {sign}, house {house(sign)} from your {base}."))
    found = times.windows(times.natal_points(chart), date(YEAR, 1, 1), date(YEAR, 12, 31))
    used = set()
    for month in range(1, 13):
        sign = sky["sun"][month]
        text, why = [b["month"][str(house(sign))]], [f"The Sun starts the month in {sign}, house {house(sign)} from your {base}."]
        for w in sorted((w for w in found if w["peak"].month == month), key=lambda w: w["off"]):
            mood = "easy" if w["mood"] == "easy" or (w["mood"] == "together" and w["planet"] in ("Jupiter", "Neptune")) else "tense"
            key = f"{w['planet']}.{w['point']}.{mood}"
            if key in used or len(text) == 3:
                continue
            used.add(key)
            text.append(b["touch"][key])
            why.append(f"{w['planet']} is in {w['type']} with your {w['point']}, closest around "
                       f"{times.MONTHS[w['peak'].month - 1]} {w['peak'].day}.")
        items = [f"{name} around {times.MONTHS[d.month - 1]} {d.day} in {s}: "
                 f"{'a good time to begin something about' if name == 'New Moon' else 'something comes clear about'} "
                 f"{texts.HOUSE[house(s)]}." for d, name, s in sky["moons"][month]]
        out.append(_section(f"{times.MONTHS[month - 1]} {YEAR}", *text, items=items, why=" ".join(why)))
    out.append(_section("Three things to carry through the year", items=b["try"][str(homes[-1])]))
    return out


# ---- all of them ----

def build(product, person, partner=None, on=None, sample=False):
    if not blocks(product):
        return None
    on = on or date.today()
    if product == "ardhanarishvara_report":
        if not partner:
            raise WesternInputError("partner is required")
        sections = ardhanarishvara(person, partner)
    else:
        if product in FOR_ADULTS and not old_enough(person, 18, on):
            raise WesternInputError("This report is for people 18 and over.")
        sections = kama(person, on) if product == "kama_report" else samvatsara(person)
    name, meaning = NAMES[product]
    out = {"product": product, "name": name, "meaning": meaning, "sample": sample,
           "note": "For self-reflection and entertainment."}
    if sample:  # the reader's own first page, and the titles of the rest
        return {**out, "sections": sections[:1], "more": [s["title"] for s in sections[1:]]}
    return {**out, "sections": sections, "more": []}
