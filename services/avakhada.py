"""BC-2 -- Avakhada / basic birth details for the free kundali result.

Pure function over the already-computed sidereal planet records
(calculate_planet_positions output: needs 'longitude' on Sun, Moon and
the Ascendant). Reuses the locked ashtakoot tables and panchang name
lists so the values match Kundli Milan and Panchang exactly.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from modules.love.ashtakoot_love import (
    NAKSHATRA_TO_GANA,
    NAKSHATRA_TO_NADI,
    RASHI_TO_VARNA,
    RASHI_TO_VASHYA,
    FEMALE_NAK_TO_YONI,
    _resolve_sagittarius_capricorn_group,
)
from services.panchang_engine import (
    KARAN_HI,
    KARANS_FIXED,
    KARANS_REPEATING,
    TITHI_NAMES,
    TITHI_NAMES_HI,
    YOGAS,
    YOGAS_HI,
)

NAKSHATRA_LORDS = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
DASHA_YEARS = {"Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7,
               "Rahu": 18, "Jupiter": 16, "Saturn": 19, "Mercury": 17}
SIGN_LORDS = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury",
              "Venus", "Mars", "Jupiter", "Saturn", "Saturn", "Jupiter"]
SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
         "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

HI = {
    # varna / vashya / yoni / gana / nadi / paksha / weekday values
    "Brahmin": "ब्राह्मण", "Kshatriya": "क्षत्रिय", "Vaishya": "वैश्य", "Shudra": "शूद्र",
    "Chatushpada": "चतुष्पद", "Nara": "नर", "Jalchar": "जलचर", "Vanacara": "वनचर", "Keeta": "कीट",
    "Ashwa": "अश्व", "Gaja": "गज", "Mesha": "मेष", "Sarpa": "सर्प", "Shwan": "श्वान",
    "Marjar": "मार्जार", "Mushak": "मूषक", "Go": "गौ", "Mahish": "महिष", "Vyaghra": "व्याघ्र",
    "Mriga": "मृग", "Vanar": "वानर", "Nakul": "नकुल", "Simha": "सिंह",
    "Deva": "देव", "Manushya": "मनुष्य", "Rakshasa": "राक्षस",
    "Aadi": "आदि", "Madhya": "मध्य", "Antya": "अन्त्य",
    "Shukla": "शुक्ल", "Krishna": "कृष्ण",
    "Monday": "सोमवार", "Tuesday": "मंगलवार", "Wednesday": "बुधवार", "Thursday": "गुरुवार",
    "Friday": "शुक्रवार", "Saturday": "शनिवार", "Sunday": "रविवार",
}


def _karan_name(sun: float, moon: float) -> str:
    # 60 half-tithi slots; slot 1 = Kimstughna, 2..57 repeating, 58-60 fixed.
    slot = int(((moon - sun) % 360) // 6) + 1
    if slot == 1:
        return "Kimstughna"
    if slot <= 57:
        return KARANS_REPEATING[(slot - 2) % 7]
    return KARANS_FIXED[slot - 58]


def _pair(en: Optional[str], hi: Optional[str] = None) -> Dict[str, Optional[str]]:
    return {"en": en, "hi": hi if hi is not None else HI.get(en or "", en)}


def build_avakhada(planets: List[Dict[str, Any]], dob: str, tob: str) -> Optional[Dict[str, Any]]:
    by = {p.get("name"): p for p in planets or []}
    sun, moon = by.get("Sun"), by.get("Moon")
    asc = next((p for p in planets or [] if str(p.get("name", "")).startswith("Ascendant")), None)
    if not sun or not moon or sun.get("longitude") is None or moon.get("longitude") is None:
        return None

    s, m = float(sun["longitude"]) % 360, float(moon["longitude"]) % 360
    diff = (m - s) % 360
    tithi_num = int(diff // 12) + 1
    paksha = "Shukla" if tithi_num <= 15 else "Krishna"
    yoga_idx = int(((s + m) % 360) // (360 / 27))
    karan = _karan_name(s, m)

    nak_size = 360 / 27
    nak_idx = int(m // nak_size)
    nak_lord = NAKSHATRA_LORDS[nak_idx % 9]
    remaining_years = (1 - (m % nak_size) / nak_size) * DASHA_YEARS[nak_lord]
    y = int(remaining_years)
    months_f = (remaining_years - y) * 12
    mo = int(months_f)
    d = int(round((months_f - mo) * 30))
    if d == 30:
        mo, d = mo + 1, 0
    if mo == 12:
        y, mo = y + 1, 0

    moon_sign = moon.get("sign")
    moon_nak = moon.get("nakshatra")
    if moon_sign in ("Sagittarius", "Capricorn"):
        vashya = _resolve_sagittarius_capricorn_group(moon_sign, float(moon.get("degree") or 0))
    else:
        vashya = RASHI_TO_VASHYA.get(moon_sign)

    try:
        weekday = WEEKDAYS[datetime.strptime(dob, "%Y-%m-%d").weekday()]
    except (TypeError, ValueError):
        weekday = None

    asc_sign_idx = SIGNS.index(asc["sign"]) if asc and asc.get("sign") in SIGNS else None
    moon_sign_idx = SIGNS.index(moon_sign) if moon_sign in SIGNS else None
    tithi_en = TITHI_NAMES[tithi_num - 1]

    return {
        "weekday": _pair(weekday),
        "paksha": _pair(paksha),
        "tithi": _pair(tithi_en, TITHI_NAMES_HI[tithi_num - 1]),
        "yoga": _pair(YOGAS[yoga_idx], YOGAS_HI.get(YOGAS[yoga_idx], YOGAS[yoga_idx])),
        "karan": _pair(karan, KARAN_HI.get(karan, karan)),
        "lagna": asc.get("sign") if asc else None,
        "lagna_lord": SIGN_LORDS[asc_sign_idx] if asc_sign_idx is not None else None,
        "rashi": moon_sign,
        "rashi_lord": SIGN_LORDS[moon_sign_idx] if moon_sign_idx is not None else None,
        "nakshatra": moon_nak,
        "pada": moon.get("pada"),
        "nakshatra_lord": nak_lord,
        "varna": _pair(RASHI_TO_VARNA.get(moon_sign)),
        "vashya": _pair(vashya),
        "yoni": _pair(FEMALE_NAK_TO_YONI.get(moon_nak)),
        "gana": _pair(NAKSHATRA_TO_GANA.get(moon_nak)),
        "nadi": _pair(NAKSHATRA_TO_NADI.get(moon_nak)),
        "sun_sign": sun.get("sign"),
        "dasha_balance": {"lord": nak_lord, "years": y, "months": mo, "days": d},
    }
