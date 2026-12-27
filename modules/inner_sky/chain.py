"""The chain of the next 90 days on one path: dated turns and good days. Rules and fixed texts, no AI.

A turn is a day when something that reaches the house of the path really changes: a new antardasha or
pratyantardasha, Jupiter, Saturn, Rahu or Ketu beginning or ending their contact, Mars, Venus, the Sun or
Mercury arriving. The turns are picked calendar month by calendar month from a fixed first month, so a date and its text,
once shown, stay until they are over.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import List, Optional

from modules.dasha_phase.evidence import ASPECTS, periods, quality, sub_periods
from modules.inner_sky.chain_texts import TEXTS
from modules.inner_sky.check import Facts, Sky, _house, _planet, _why
from modules.inner_sky.month import PATH_HOUSE, _touch, level_of, month_view
from modules.payments.baby_kundali_evidence import CHANDRA_GOOD, TARA_GOOD, chandra_house, tara_bal

DAYS = 90
MAX_PER_MONTH, GAP = 2, 6
FIRST_MONTH = date(2026, 12, 1)  # the texts of a tone take turns from here on


def _pair(t: tuple) -> dict:
    return dict(zip(("en", "hi"), t))


class _Chain:
    def __init__(self, f: Facts, kundali: dict, path: str):
        self.f, self.path, self.house = f, path, PATH_HOUSE[path]
        self.rows = periods(kundali)
        self.used = {"good": 0, "mid": 0, "slow": 0}

    def running(self, d: date) -> Optional[tuple]:
        """(mahadasha, antardasha, pratyantardasha) lords on a day."""
        p = next((p for p in self.rows if p["start"] <= d < p["end"]), None)
        s = p and next((s for s in sub_periods(p["antar"], p["start"], p["end"]) if s["start"] <= d < s["end"]), None)
        return s and (p["maha"], p["antar"], s["lord"])

    def acting(self, planet: str, d: date) -> bool:
        gap = ((self.f.lagna + self.house - 1) % 12 - self.f.sky.sign(planet, d)) % 12 + 1
        return gap == 1 or (planet not in ("Rahu", "Ketu") and gap in ASPECTS.get(planet, (7,)))

    def level(self, d: date, lords: tuple) -> int:
        maha, antar, small = lords
        ease = max(-1, min(1, quality(self.f.chart, maha, antar)))
        return level_of(ease + _touch(self.f, antar, self.house) + _touch(self.f, small, self.house)
                        + self.acting("Jupiter", d) - self.acting("Saturn", d))

    def changes(self, d: date) -> List[tuple]:
        """What begins or ends on a day: (weight, good 1 / neutral 0 / heavy -1, reason)."""
        before, now, out = self.running(d - timedelta(days=1)), self.running(d), []
        h = _house(self.house)
        if before and now and before != now:
            big = before[:2] != now[:2]
            lord = now[1] if big else now[2]
            kind = ("sub-period", "अंतर्दशा") if big else ("small period", "छोटा दौर")
            starts = "शुरू होती है" if big else "शुरू होता है"
            sign = _touch(self.f, lord, self.house)
            of = ("’s", "की" if big else "का")
            why = (_why("{p}{o} {k} begins. In your birth chart it reaches your {h} house.",
                        "{p} {o} {k} " + starts + "। जन्म कुंडली में इसका असर आपके {h} भाव पर है।",
                        p=_planet(lord), o=of, k=kind, h=h) if sign else
                   _why("{p}{o} {k} begins, so the pace of these weeks changes.",
                        "{p} {o} {k} " + starts + ", इसलिए इन हफ़्तों की चाल बदलती है।", p=_planet(lord), o=of, k=kind))
            out.append((6 if big and sign else 5 if sign else 3 if big else 2, sign, why))
        for planet in ("Jupiter", "Saturn", "Rahu", "Ketu", "Mars", "Venus", "Sun", "Mercury"):
            was, acts = self.acting(planet, d - timedelta(days=1)), self.acting(planet, d)
            if was == acts:
                continue
            if acts:
                sign = {"Jupiter": 1, "Venus": 1, "Saturn": -1, "Rahu": -1, "Ketu": -1}.get(
                    planet, 1 if self.house in (10, 11) else -1 if planet == "Mars" else planet == "Mercury")
                weight = {"Mars": 3, "Venus": 3, "Sun": 1, "Mercury": 1}.get(planet, 4)
                why = _why("{p} begins to act on your {h} house.", "{p} का असर आपके {h} भाव पर शुरू होता है।",
                           p=_planet(planet), h=h)
            elif planet in ("Jupiter", "Saturn", "Rahu", "Ketu"):
                weight, sign = 3, 0 if planet == "Jupiter" else 1
                why = _why("{p} stops acting on your {h} house.", "{p} का असर आपके {h} भाव से हटता है।",
                           p=_planet(planet), h=h)
            else:
                continue
            out.append((weight, sign, why))
        return out

    def month(self, first: date) -> List[dict]:
        """The turns of one calendar month: the strongest, and a second one only if it is strong too."""
        found, d = [], first
        while d.month == first.month:
            lords = self.running(d)
            if lords:
                found += [(-w, d, sign, why, lords) for w, sign, why in self.changes(d)]
            d += timedelta(days=1)
        taken: List[tuple] = []
        for e in sorted(found, key=lambda e: e[:2]):
            if len(taken) == MAX_PER_MONTH or (taken and -e[0] < 2):
                break
            if all(abs((e[1] - t[1]).days) >= GAP for t in taken):
                taken.append(e)
        out = []
        for _, d, sign, why, lords in sorted(taken, key=lambda e: e[1]):
            level = self.level(d, lords)
            tone = "good" if sign > 0 and level else "slow" if sign < 0 and level < 2 else "mid"
            texts = TEXTS[self.path][tone]
            title, what, do = texts[self.used[tone] % len(texts)]
            self.used[tone] += 1
            out.append({"date": d.isoformat(), "tone": tone, "title": _pair(title), "what": _pair(what),
                        "why": _pair(why), "do": _pair(do)})
        return out

    def good_days(self) -> List[str]:
        """Tara and Chandra bal are good, and the Moon stands in, opposite or in trine to the house of the path."""
        moon, out = self.f.chart.planets["Moon"], []

        def good(quarter: int, near: bool = True) -> bool:  # one of the 108 quarters of the nakshatras
            sign = quarter // 9
            return (tara_bal(moon["nakshatra"], quarter // 4) in TARA_GOOD and chandra_house(moon["sign"], sign) in CHANDRA_GOOD
                    and (not near or (sign - self.f.lagna - self.house + 1) % 12 in (0, 4, 6, 8)))

        # In some charts those signs hardly ever have both; there a waxing Moon takes the place of the third rule.
        near = sum(good(q) for q in range(108)) >= 7
        for n in range(1, DAYS + 1):
            d = self.f.today + timedelta(days=n)
            longitude = self.f.sky.longitude("Moon", d)
            waxing = (longitude - self.f.sky.longitude("Sun", d)) % 360 < 180
            if good(int(longitude * 108 // 360), near) and (near or waxing):
                out.append(d.isoformat())
        return out


def chain_view(kundali: dict, born: date, today: date, path: str, member: bool, sky: Optional[Sky] = None) -> dict:
    """Everyone gets this month's line, the numbers, and the date and name of each turn. What changes, why and
    what to do, and the good days themselves, are sent to members only."""
    f = Facts(kundali, born, today, sky)
    chain, last, turns = _Chain(f, kundali, path), today + timedelta(days=DAYS), []
    first = min(FIRST_MONTH, today.replace(day=1))
    while first <= last:
        turns += [t for t in chain.month(first) if today.isoformat() < t["date"] <= last.isoformat()]
        first = (first + timedelta(days=32)).replace(day=1)
    good = chain.good_days()
    now = month_view(kundali, born, today, f.sky)["paths"][path]
    out = {"member": member, "path": path, "days": DAYS, "today": today.isoformat(), "now": now["text"],
           "turns": turns if member else [{"date": t["date"], "title": t["title"]} for t in turns],
           "good_count": len(good)}
    if member:
        out["good_days"] = good
    return out
