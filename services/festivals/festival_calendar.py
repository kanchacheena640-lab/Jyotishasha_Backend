"""Yearly Hindu festival calendar for any place and time zone (Dec 2026).

Built for the USA / Canada festival pages: the same festival can fall on a
different calendar date in New York than in India, because the tithi that
decides it is checked at the LOCAL sunrise / noon / pradosh / midnight.

Method (one rule per festival, Drik-style karmakala):
* Every check is a window of local time on one local calendar day
  (udaya = sunrise, purvahna / madhyahna / aparahna = 2nd / 3rd / 4th fifth
  of the daytime, pradosh = 2h24m after sunset, nishita = 48 min around the
  midpoint of the night, moonrise = from moonrise for 1 hour, sunset = last
  30 min before sunset).
* The festival day is the day whose window has the most time inside the
  target tithi of the target Amanta month (Adhik months skipped). Tie -> the
  earlier day. Udaya is a single instant at sunrise.
* Makar Sankranti: day of the Sun's sidereal entry into Makara in the local
  zone; an entry after local sunset moves it to the next day.
* Holi (Rangwali) = the day after Holika Dahan; Govardhan Puja = the day
  after Diwali (matches Drik Panchang for 2027 in India and the USA).

Not modelled (needs astrologer review, flagged in the output): Bhadra for
Holika Dahan / Raksha Bandhan, Shravan nakshatra, Vaishnava vs Smarta
Janmashtami, regional (Purnimanta vs Amanta) naming beyond the month rule.

astro_core works in naive IST; every instant here is converted to naive IST
before a tithi / month lookup and back to the local zone for display.

CLI (writes the JSON the website commits):
    python -m services.festivals.festival_calendar --year 2027 --out /tmp/f.json
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import swisseph as swe
from astral import Observer
from astral.moon import moonrise as astral_moonrise

from lahiri_mode import ensure_lahiri_mode
from services.astro_core import _tithi_number_at
from services.lunar_month_engine import HINDU_MONTHS, get_amanta_month
from services.sun_calc import calculate_sunrise_sunset

IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")
SAMPLE = timedelta(minutes=6)

# Amanta month index: Chaitra 0 ... Phalguna 11. Tithi 1-15 Shukla, 16-30 Krishna.
FESTIVALS = [
    # key, English, Hindi, amanta month, tithi, karmakala
    ("vasant_panchami", "Vasant Panchami", "वसंत पंचमी", 10, 5, "purvahna"),
    ("maha_shivaratri", "Maha Shivaratri", "महाशिवरात्रि", 10, 29, "nishita"),
    ("holika_dahan", "Holika Dahan", "होलिका दहन", 11, 15, "pradosh"),
    ("chaitra_navratri", "Chaitra Navratri / Ugadi / Gudi Padwa", "चैत्र नवरात्रि / उगादि / गुड़ी पड़वा", 0, 1, "udaya"),
    ("ram_navami", "Ram Navami", "राम नवमी", 0, 9, "madhyahna"),
    ("hanuman_jayanti", "Hanuman Jayanti", "हनुमान जयंती", 0, 15, "udaya"),
    ("akshaya_tritiya", "Akshaya Tritiya", "अक्षय तृतीया", 1, 3, "purvahna"),
    ("guru_purnima", "Guru Purnima", "गुरु पूर्णिमा", 3, 15, "udaya"),
    ("nag_panchami", "Nag Panchami", "नाग पंचमी", 4, 5, "udaya"),
    ("raksha_bandhan", "Raksha Bandhan", "रक्षा बंधन", 4, 15, "aparahna"),
    ("janmashtami", "Krishna Janmashtami", "कृष्ण जन्माष्टमी", 4, 23, "udaya"),
    ("ganesh_chaturthi", "Ganesh Chaturthi", "गणेश चतुर्थी", 5, 4, "madhyahna"),
    ("sharad_navratri", "Sharad Navratri begins", "शारदीय नवरात्रि आरंभ", 6, 1, "udaya"),
    ("dussehra", "Dussehra (Vijayadashami)", "दशहरा (विजयादशमी)", 6, 10, "aparahna"),
    ("sharad_purnima", "Sharad Purnima", "शरद पूर्णिमा", 6, 15, "nishita"),
    ("karva_chauth", "Karva Chauth", "करवा चौथ", 6, 19, "moonrise"),
    ("dhanteras", "Dhanteras", "धनतेरस", 6, 28, "pradosh"),
    ("diwali", "Diwali (Lakshmi Puja)", "दीवाली (लक्ष्मी पूजा)", 6, 30, "pradosh"),
    ("bhai_dooj", "Bhai Dooj", "भाई दूज", 7, 2, "aparahna"),
    ("chhath_puja", "Chhath Puja (Sandhya Arghya)", "छठ पूजा (संध्या अर्घ्य)", 7, 6, "udaya"),
]

NEEDS_REVIEW = {
    "holika_dahan": "Bhadra not applied",
    "raksha_bandhan": "Bhadra rule applied (purnima >= 2h24m after next sunrise -> next day)",
    "janmashtami": "Ashtami at sunrise (ISKCON / widely observed date); Smarta date can be a day earlier in some cities, Rohini not checked",
}


def _to_ist_naive(dt):
    return dt.astimezone(IST).replace(tzinfo=None)


def _ist_naive_to(dt_ist_naive, tz):
    return dt_ist_naive.replace(tzinfo=IST).astimezone(tz)


class _Place:
    def __init__(self, lat, lon, tz_name):
        self.lat, self.lon, self.tz_name = lat, lon, tz_name
        self.tz = ZoneInfo(tz_name)
        self._sun = {}

    def sun(self, d: date):
        """(sunrise, sunset) as naive IST for the local calendar date d."""
        if d not in self._sun:
            sr, ss = calculate_sunrise_sunset(datetime(d.year, d.month, d.day), self.lat, self.lon, tz=self.tz_name)
            self._sun[d] = (_to_ist_naive(sr), _to_ist_naive(ss))
        return self._sun[d]

    def moonrise(self, d: date):
        """Moonrise on local date d (naive IST), or None."""
        try:
            mr = astral_moonrise(Observer(latitude=self.lat, longitude=self.lon), d, tzinfo=self.tz)
        except Exception:
            return None
        if mr is None:
            return None
        return _to_ist_naive(mr)

    def window(self, d: date, rule):
        sr, ss = self.sun(d)
        day = ss - sr
        if rule == "udaya":
            return sr, sr
        if rule == "purvahna":
            return sr + day / 5, sr + day * 2 / 5
        if rule == "madhyahna":
            return sr + day * 2 / 5, sr + day * 3 / 5
        if rule == "aparahna":
            return sr + day * 3 / 5, sr + day * 4 / 5
        if rule == "pradosh":
            return ss, ss + timedelta(minutes=144)
        if rule == "sunset":
            return ss - timedelta(minutes=30), ss
        if rule == "nishita":
            nsr, _ = self.sun(d + timedelta(days=1))
            mid = ss + (nsr - ss) / 2
            return mid - timedelta(minutes=24), mid + timedelta(minutes=24)
        if rule == "moonrise":
            mr = self.moonrise(d)
            if mr is None or mr < ss - timedelta(hours=2):
                # moon rose in the day or not at all on d: use the evening
                return ss, ss + timedelta(minutes=144)
            return mr, mr + timedelta(hours=1)
        raise ValueError(rule)


@lru_cache(maxsize=4096)
def _month_at(dt_ist):
    m = get_amanta_month(dt_ist)
    return m["index"], m["is_adhik"]


def _matches(dt_ist, month, tithi):
    if _tithi_number_at(dt_ist) != tithi:
        return False
    idx, adhik = _month_at(dt_ist)
    return idx == month and not adhik


def _overlap(place, d, month, tithi, rule):
    a, b = place.window(d, rule)
    if a == b:
        return 1.0 if _matches(a, month, tithi) else 0.0
    n, hits, t = 0, 0, a
    while t <= b:
        n += 1
        hits += _matches(t, month, tithi)
        t += SAMPLE
    return hits / n


def _tithi_bounds(dt_ist, tithi):
    """Start / end (naive IST) of the tithi running at dt_ist."""
    def edge(direction):
        lo = dt_ist
        hi = dt_ist + direction * timedelta(hours=30)
        # bisect the boundary between inside (lo) and outside (hi)
        step = direction * timedelta(hours=1)
        probe = dt_ist
        while _tithi_number_at(probe + step) == tithi:
            probe += step
        lo, hi = probe, probe + step
        while abs((hi - lo).total_seconds()) > 30:
            mid = lo + (hi - lo) / 2
            if _tithi_number_at(mid) == tithi:
                lo = mid
            else:
                hi = mid
        return lo
    return edge(-1), edge(1)


def _sun_sidereal(dt_ist):
    ensure_lahiri_mode()
    utc = dt_ist - timedelta(hours=5, minutes=30)
    jd = swe.julday(utc.year, utc.month, utc.day, utc.hour + utc.minute / 60 + utc.second / 3600)
    return swe.calc_ut(jd, swe.SUN, swe.FLG_SIDEREAL | swe.FLG_SWIEPH)[0][0] % 360


def _makar_sankranti(year, place):
    lo = datetime(year, 1, 1)
    hi = datetime(year, 1, 31)
    while (hi - lo).total_seconds() > 30:
        mid = lo + (hi - lo) / 2
        if 180 < _sun_sidereal(mid) < 270:
            lo = mid
        else:
            hi = mid
    local = _ist_naive_to(hi, place.tz)
    d = local.date()
    _, ss = place.sun(d)
    if hi > ss:
        d += timedelta(days=1)
    return d, hi


def _find_festival(year, place, month, tithi, rule):
    """Best local date in `year` for (month, tithi, rule)."""
    best = None
    d = date(year, 1, 1) - timedelta(days=1)
    end = date(year, 12, 31) + timedelta(days=1)
    while d <= end:
        sr, _ = place.sun(d)
        t_sr = _tithi_number_at(sr)
        diff = (tithi - t_sr) % 30
        if diff > 2 and diff < 28:
            # target tithi is days away: jump ahead (a tithi is < 1.1 day)
            d += timedelta(days=max(1, int(diff * 0.9) - 2))
            continue
        score = _overlap(place, d, month, tithi, rule)
        if score > 0 and (best is None or score > best[1]):
            best = (d, score)
        elif best is not None and score == 0:
            break
        d += timedelta(days=1)
    if best is None:
        # tithi missed every window (kshaya at that time): take the day on
        # which the tithi begins
        d = date(year, 1, 1)
        while d <= date(year, 12, 31):
            sr, _ = place.sun(d)
            nsr, _ = place.sun(d + timedelta(days=1))
            t = sr
            while t < nsr:
                if _matches(t, month, tithi):
                    return d, 0.0
                t += timedelta(hours=1)
            d += timedelta(days=1)
        return None, 0.0
    return best


def _raksha_bhadra_shift(place, d):
    """Bhadra (Vishti) = first half of Purnima. If it still runs at the end of
    the aparahna on day d and Purnima lasts at least 3 muhurtas (2h24m) after
    the next sunrise, Raksha Bandhan moves to the next day."""
    a, b = place.window(d, "aparahna")
    probe = a
    while not _tithi_number_at(probe) == 15:
        probe += SAMPLE
    start, end = _tithi_bounds(probe, 15)
    bhadra_end = start + (end - start) / 2
    if bhadra_end <= b:
        return d
    nsr, _ = place.sun(d + timedelta(days=1))
    if end >= nsr + timedelta(minutes=144):
        return d + timedelta(days=1)
    return d


def _fmt_local(dt_ist, tz):
    return _ist_naive_to(dt_ist, tz).strftime("%Y-%m-%d %H:%M")


def festival_calendar(year, lat, lon, tz_name="Asia/Kolkata"):
    place = _Place(lat, lon, tz_name)
    out = []

    ms_day, ms_instant = _makar_sankranti(year, place)
    out.append({
        "key": "makar_sankranti", "name_en": "Makar Sankranti / Pongal", "name_hi": "मकर संक्रांति / पोंगल",
        "date": ms_day.isoformat(), "rule": "sankranti",
        "sankranti_time": _fmt_local(ms_instant, place.tz),
    })

    for key, en, hi, month, tithi, rule in FESTIVALS:
        d, score = _find_festival(year, place, month, tithi, rule)
        if d is None:
            continue
        if key == "raksha_bandhan":
            d = _raksha_bhadra_shift(place, d)
        a, b = place.window(d, rule)
        probe = a
        while probe <= b and not _matches(probe, month, tithi):
            probe += SAMPLE
        if not _matches(probe, month, tithi):
            probe = a
            while not _matches(probe, month, tithi):
                probe += timedelta(minutes=30)
        start, endt = _tithi_bounds(probe, tithi)
        row = {
            "key": key, "name_en": en, "name_hi": hi, "date": d.isoformat(), "rule": rule,
            "month": HINDU_MONTHS[month], "tithi": tithi,
            "tithi_start": _fmt_local(start, place.tz), "tithi_end": _fmt_local(endt, place.tz),
            "window_share": round(score, 2),
        }
        if key in NEEDS_REVIEW:
            row["review_note"] = NEEDS_REVIEW[key]
        out.append(row)
        if key == "diwali":
            out.append({
                "key": "govardhan_puja", "name_en": "Govardhan Puja", "name_hi": "गोवर्धन पूजा",
                "date": (d + timedelta(days=1)).isoformat(), "rule": "day_after_diwali",
            })
        if key == "holika_dahan":
            out.append({
                "key": "holi", "name_en": "Holi (Rangwali)", "name_hi": "होली (रंगवाली)",
                "date": (d + timedelta(days=1)).isoformat(), "rule": "day_after_holika_dahan",
            })

    out.sort(key=lambda r: r["date"])
    return {"year": year, "timezone": tz_name, "latitude": lat, "longitude": lon, "festivals": out}


# Places used by the website (keep in sync with lib/panchang/cities.ts slugs).
WEBSITE_PLACES = {
    "india": (28.6139, 77.2090, "Asia/Kolkata"),
    "new-york": (40.7128, -74.0060, "America/New_York"),
    "toronto": (43.6532, -79.3832, "America/Toronto"),
    "chicago": (41.8781, -87.6298, "America/Chicago"),
    "houston": (29.7604, -95.3698, "America/Chicago"),
    "dallas": (32.7767, -96.7970, "America/Chicago"),
    "bay-area": (37.5485, -121.9886, "America/Los_Angeles"),
}


def website_calendar(year):
    return {slug: festival_calendar(year, *place) for slug, place in WEBSITE_PLACES.items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--out")
    args = p.parse_args()
    data = website_calendar(args.year)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)
