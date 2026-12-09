"""Baby Janam Kundali report (Rs499): deterministic evidence.

Everything a parent reads as a fact (nakshatra, pada, naamakshar, birth panchang,
Gand Mool, doshas, dasha ages, sanskar muhurat dates) is computed here from the
standard calculate_full_kundali() output and the existing Panchang/Muhurat engines.
The AI only interprets these facts; it never produces them.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Callable, List, Optional

PRODUCT_SLUG = "baby_janam_kundali_report"
MAX_AGE_DAYS = 5 * 366  # babies and young children (0-5 years)

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra", "Punarvasu", "Pushya", "Ashlesha",
    "Magha", "Purva Phalguni", "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha",
    "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha",
    "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
]
NAKSHATRAS_HI = [
    "अश्विनी", "भरणी", "कृत्तिका", "रोहिणी", "मृगशिरा", "आर्द्रा", "पुनर्वसु", "पुष्य", "आश्लेषा", "मघा",
    "पूर्व फाल्गुनी", "उत्तर फाल्गुनी", "हस्त", "चित्रा", "स्वाति", "विशाखा", "अनुराधा", "ज्येष्ठा", "मूल",
    "पूर्वाषाढ़ा", "उत्तराषाढ़ा", "श्रवण", "धनिष्ठा", "शतभिषा", "पूर्व भाद्रपद", "उत्तर भाद्रपद", "रेवती",
]
_ALIASES = {"dhanishtha": "Dhanishta", "jyeshta": "Jyeshtha", "moola": "Mula", "shatabhishak": "Shatabhisha"}

# Avakahada Chakra: one syllable per pada (same table as the website's /baby-names page).
SYLLABLES = [
    ("Chu", "Che", "Cho", "La"), ("Li", "Lu", "Le", "Lo"), ("A", "I", "U", "E"), ("O", "Va", "Vi", "Vu"),
    ("Ve", "Vo", "Ka", "Ki"), ("Ku", "Gha", "Na", "Chha"), ("Ke", "Ko", "Ha", "Hi"), ("Hu", "He", "Ho", "Da"),
    ("Di", "Du", "De", "Do"), ("Ma", "Mi", "Mu", "Me"), ("Mo", "Ta", "Ti", "Tu"), ("Te", "To", "Pa", "Pi"),
    ("Pu", "Sha", "Na", "Tha"), ("Pe", "Po", "Ra", "Ri"), ("Ru", "Re", "Ro", "Ta"), ("Ti", "Tu", "Te", "To"),
    ("Na", "Ni", "Nu", "Ne"), ("No", "Ya", "Yi", "Yu"), ("Ye", "Yo", "Bha", "Bhi"), ("Bhu", "Dha", "Pha", "Dha"),
    ("Bhe", "Bho", "Ja", "Ji"), ("Khi", "Khu", "Khe", "Kho"), ("Ga", "Gi", "Gu", "Ge"), ("Go", "Sa", "Si", "Su"),
    ("Se", "So", "Da", "Di"), ("Du", "Tha", "Jha", "Na"), ("De", "Do", "Cha", "Chi"),
]
SYLLABLES_HI = [
    ("चु", "चे", "चो", "ला"), ("ली", "लू", "ले", "लो"), ("अ", "ई", "उ", "ए"), ("ओ", "वा", "वी", "वु"),
    ("वे", "वो", "का", "की"), ("कु", "घ", "ङ", "छ"), ("के", "को", "हा", "ही"), ("हु", "हे", "हो", "डा"),
    ("डी", "डू", "डे", "डो"), ("मा", "मी", "मू", "मे"), ("मो", "टा", "टी", "टू"), ("टे", "टो", "पा", "पी"),
    ("पू", "ष", "ण", "ठ"), ("पे", "पो", "रा", "री"), ("रू", "रे", "रो", "ता"), ("ती", "तू", "ते", "तो"),
    ("ना", "नी", "नू", "ने"), ("नो", "या", "यी", "यू"), ("ये", "यो", "भा", "भी"), ("भू", "धा", "फा", "ढा"),
    ("भे", "भो", "जा", "जी"), ("खी", "खू", "खे", "खो"), ("गा", "गी", "गु", "गे"), ("गो", "सा", "सी", "सू"),
    ("से", "सो", "दा", "दी"), ("दू", "थ", "झ", "ञ"), ("दे", "दो", "चा", "ची"),
]
# Gand Mool: the junction nakshatras ruled by Ketu (Ashwini, Magha, Mula) and Mercury (Ashlesha, Jyeshtha, Revati).
GAND_MOOL = {"Ashwini", "Ashlesha", "Magha", "Jyeshtha", "Mula", "Revati"}

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius",
         "Capricorn", "Aquarius", "Pisces"]
SIGNS_HI = ["मेष", "वृषभ", "मिथुन", "कर्क", "सिंह", "कन्या", "तुला", "वृश्चिक", "धनु", "मकर", "कुंभ", "मीन"]
PLANETS_HI = {"Sun": "सूर्य", "Moon": "चंद्र", "Mars": "मंगल", "Mercury": "बुध", "Jupiter": "गुरु", "Venus": "शुक्र",
              "Saturn": "शनि", "Rahu": "राहु", "Ketu": "केतु"}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WEEKDAYS_HI = {"Monday": "सोमवार", "Tuesday": "मंगलवार", "Wednesday": "बुधवार", "Thursday": "गुरुवार",
               "Friday": "शुक्रवार", "Saturday": "शनिवार", "Sunday": "रविवार"}

YOGS = {
    "gajakesari_yog": ("Gajakesari Yog", "गजकेसरी योग"), "budh_aditya_yog": ("Budh-Aditya Yog", "बुधादित्य योग"),
    "panch_mahapurush_yog": ("Panch Mahapurush Yog", "पंच महापुरुष योग"), "dhan_yog": ("Dhan Yog", "धन योग"),
    "lakshmi_yog": ("Lakshmi Yog", "लक्ष्मी योग"), "parashari_rajyog": ("Parashari Rajyog", "पाराशरी राजयोग"),
    "adhi_rajyog": ("Adhi Rajyog", "अधि राजयोग"), "chandra_mangal_yog": ("Chandra-Mangal Yog", "चंद्र-मंगल योग"),
    "neechbhang_rajyog": ("Neechbhang Rajyog", "नीचभंग राजयोग"), "vipreet_rajyog": ("Vipreet Rajyog", "विपरीत राजयोग"),
    "kuber_rajyog": ("Kuber Rajyog", "कुबेर राजयोग"), "shubh_kartari_yog": ("Shubh Kartari Yog", "शुभ कर्तरी योग"),
    "dharma_karmadhipati_rajyog": ("Dharma-Karmadhipati Yog", "धर्म-कर्माधिपति योग"),
    "rajya_sambandh_rajyog": ("Rajya Sambandh Rajyog", "राज्य संबंध राजयोग"),
}

# Sanskar windows (days from birth), traditional ages. Only dates after the order day are offered.
SANSKARS = [
    # (key, rules file in rules/, en, hi, window start day, window end day)
    ("naamkaran", "naamkaran", "Naamkaran (naming)", "नामकरण", 11, 45),
    ("annaprashan", "annaprashan", "Annaprashan (first grain)", "अन्नप्राशन", 165, 365),
    ("karnavedha", "karnavedha", "Karnavedha (ear piercing)", "कर्णवेध", 180, 3 * 365),
    ("mundan", "mundan", "Mundan (first haircut)", "मुंडन", 330, 3 * 365),
]
SCAN_DAYS = 45      # days scanned per sanskar (Panchang results are cached and shared)
DATES_PER_SANSKAR = 3

TARA_GOOD = {2, 4, 6, 8, 9}
TARA_BAD = {3, 5, 7}
CHANDRA_GOOD = {1, 3, 6, 7, 10, 11}
CHANDRA_BAD = {4, 8, 12}


class BabyKundaliEvidenceError(Exception):
    pass


def nakshatra_index(name) -> int:
    """0-26 for a backend nakshatra name; raises on an unknown name."""
    raw = str(name or "").strip()
    raw = _ALIASES.get(raw.lower().replace(" ", ""), raw)
    for i, n in enumerate(NAKSHATRAS):
        if n.lower().replace(" ", "") == raw.lower().replace(" ", ""):
            return i
    raise BabyKundaliEvidenceError(f"Unknown nakshatra {name!r}")


def sign_index(name) -> int:
    try:
        return SIGNS.index(str(name).strip())
    except ValueError:
        raise BabyKundaliEvidenceError(f"Unknown sign {name!r}")


def tara_bal(birth_idx: int, day_idx: int) -> int:
    """Tara 1-9 counting from the birth nakshatra (both 0-26)."""
    count = ((day_idx - birth_idx) % 27) + 1
    return ((count - 1) % 9) + 1


def chandra_house(birth_sign: int, day_sign: int) -> int:
    return ((day_sign - birth_sign) % 12) + 1


def sign_from_nakshatra_pada(n_idx: int, pada: int) -> int:
    """0-11 Moon sign from a 0-26 nakshatra and pada 1-4 (9 padas per sign)."""
    return (n_idx * 4 + (pada - 1)) // 9


def birth_panchang(sun_lon: float, moon_lon: float, dob: str) -> dict:
    """Tithi, paksha, yoga and karana at the birth moment from the sidereal Sun/Moon longitudes."""
    from services.panchang_engine import TITHI_NAMES, YOGAS, _karan_name_for_slot

    diff = (moon_lon - sun_lon) % 360.0
    tithi = int(diff // 12) + 1
    yoga_idx = int(((sun_lon + moon_lon) % 360.0) // (360.0 / 27))
    karan = _karan_name_for_slot(min(int(diff // 6.0) + 1, 60))
    weekday = WEEKDAYS[date.fromisoformat(dob).weekday()]
    return {
        "tithi_number": tithi, "tithi": TITHI_NAMES[tithi - 1], "paksha": "Shukla" if tithi <= 15 else "Krishna",
        "yoga": YOGAS[yoga_idx], "karan": karan, "weekday": weekday,
    }


def _planet(kundali: dict, name: str) -> dict:
    for p in kundali.get("Planets") or kundali.get("planets") or []:
        if p.get("name") == name:
            return p
    raise BabyKundaliEvidenceError(f"{name} missing from kundali")


def _dosh_states(kundali: dict) -> dict:
    s = ((kundali.get("manglik_dosh") or {}).get("status") or {}).get("strength")
    manglik = {"Strong": "present", "Partial": "present", "Cancelled": "cancelled", "None": "absent"}.get(s, "unknown")
    heading = str((kundali.get("kaalsarp_dosh") or {}).get("heading") or "")
    if not heading:
        kaalsarp = "unknown"
    elif "not found" in heading.lower() or "नहीं" in heading:
        kaalsarp = "absent"
    else:
        kaalsarp = "present"
    return {"manglik": manglik, "kaalsarp": kaalsarp}


def _active_yogs(kundali: dict) -> List[dict]:
    out = []
    for key, (en, hi) in YOGS.items():
        v = kundali.get(key)
        if isinstance(v, dict) and v.get("is_active") is True:
            strength = v.get("strength") if isinstance(v.get("strength"), str) and v.get("strength") != "None" else ""
            out.append({"key": key, "en": en, "hi": hi, "strength": strength})
    return out


def _age_label(birth: date, when: date) -> tuple:
    """(years, months) from birth to `when`, floored, never negative."""
    months = max(0, (when.year - birth.year) * 12 + (when.month - birth.month) - (1 if when.day < birth.day else 0))
    return months // 12, months % 12


def dasha_timeline(kundali: dict, birth: date, years: int = 20) -> List[dict]:
    """Mahadashas that run during the first `years` years, with the child's age at start/end."""
    horizon = date(birth.year + years, birth.month, min(birth.day, 28))
    rows = []
    for md in kundali.get("Mahadasha") or []:
        start, end = date.fromisoformat(md["start"]), date.fromisoformat(md["end"])
        if end <= birth or start >= horizon:
            continue
        s, e = max(start, birth), min(end, horizon)
        rows.append({
            "lord": md["mahadasha"], "start": s.isoformat(), "end": e.isoformat(),
            "age_from": _age_label(birth, s), "age_to": _age_label(birth, e),
            "runs_beyond": end > horizon,
            "antardashas": [a["planet"] for a in md.get("antardashas", [])
                            if date.fromisoformat(a["end"]) > s and date.fromisoformat(a["start"]) < e],
            "periods": [
                {"planet": a["planet"], "start": max(date.fromisoformat(a["start"]), s).isoformat(),
                 "end": min(date.fromisoformat(a["end"]), e).isoformat(),
                 "age_from": _age_label(birth, max(date.fromisoformat(a["start"]), s)),
                 "age_to": _age_label(birth, min(date.fromisoformat(a["end"]), e))}
                for a in md.get("antardashas", [])
                if date.fromisoformat(a["end"]) > s and date.fromisoformat(a["start"]) < e
            ],
        })
    if not rows:
        raise BabyKundaliEvidenceError("No dasha rows for the first 20 years")
    return rows


class _PanchangCache:
    def __init__(self, lat: float, lon: float, fn: Callable):
        self.lat, self.lon, self.fn, self.cache = lat, lon, fn, {}

    def get(self, d: date) -> Optional[dict]:
        if d not in self.cache:
            try:
                self.cache[d] = self.fn(d, self.lat, self.lon, "en")
            except Exception:
                self.cache[d] = None
        return self.cache[d]


def gand_mool_shanti_date(birth: date, birth_idx: int, pc: _PanchangCache) -> Optional[str]:
    """First day, 20-40 days after birth, whose sunrise nakshatra is the birth nakshatra again
    (Gand Mool shanti is traditionally done when the Moon returns to it, about 27 days later)."""
    for i in range(20, 41):
        p = pc.get(birth + timedelta(days=i))
        if p and _safe_idx(p) == birth_idx:
            return (birth + timedelta(days=i)).isoformat()
    return None


def _safe_idx(p: dict) -> Optional[int]:
    try:
        return nakshatra_index(p["nakshatra"]["name"])
    except Exception:
        return None


def sanskar_dates(birth: date, today: date, birth_idx: int, birth_sign: int, pc: _PanchangCache,
                  rules_loader: Callable, scorer: Callable) -> List[dict]:
    out = []
    for key, rules_name, en, hi, start_day, end_day in SANSKARS:
        w_start, w_end = birth + timedelta(days=start_day), birth + timedelta(days=end_day)
        first = max(w_start, today + timedelta(days=1))
        if first > w_end:
            out.append({"key": key, "en": en, "hi": hi, "status": "past", "dates": []})
            continue
        rules, _ = rules_loader(rules_name)
        candidates = []
        d = first
        while d <= min(w_end, first + timedelta(days=SCAN_DAYS - 1)):
            p = pc.get(d)
            d += timedelta(days=1)
            if not p:
                continue
            idx = _safe_idx(p)
            if idx is None:
                continue
            score, _reasons = scorer(p, rules)
            pada = int(p["nakshatra"].get("pada") or 1)
            tara = tara_bal(birth_idx, idx)
            house = chandra_house(birth_sign, sign_from_nakshatra_pada(idx, pada))
            if score <= 0 or tara in TARA_BAD or house in CHANDRA_BAD:
                continue
            bonus = (1 if tara in TARA_GOOD else 0) + (1 if house in CHANDRA_GOOD else 0)
            candidates.append({"date": p["date"], "weekday": p["weekday"], "nakshatra": p["nakshatra"]["name"],
                               "tithi": p["tithi"]["name"], "score": score + bonus, "tara": tara, "chandra": house})
        best = sorted(candidates, key=lambda c: -c["score"])[:DATES_PER_SANSKAR]
        out.append({"key": key, "en": en, "hi": hi, "status": "dates" if best else "none",
                    "dates": sorted(best, key=lambda c: c["date"]),
                    "window": (w_start.isoformat(), w_end.isoformat())})
    return out


def build_baby_kundali_evidence(kundali: dict, dob: str, lat: float, lon: float, today: Optional[date] = None,
                                panchang_fn: Optional[Callable] = None) -> dict:
    from services.muhurth_engine import _load_rules, _score_and_reasons

    if panchang_fn is None:
        from services.panchang_engine import calculate_panchang as panchang_fn
    today = today or datetime.now().date()
    birth = date.fromisoformat(dob)
    if birth > today or (today - birth).days > MAX_AGE_DAYS:
        raise BabyKundaliEvidenceError("Birth date must be within the last 5 years.")

    moon, sun = _planet(kundali, "Moon"), _planet(kundali, "Sun")
    n_idx = nakshatra_index(moon.get("nakshatra"))
    pada = int(moon.get("pada") or 0)
    if pada not in (1, 2, 3, 4):
        raise BabyKundaliEvidenceError("Moon pada missing")
    moon_sign = sign_index(moon.get("sign") or kundali.get("rashi"))
    lagna_sign = sign_index(kundali.get("lagna_sign"))
    if sun.get("longitude") is None or moon.get("longitude") is None:
        raise BabyKundaliEvidenceError("Sun/Moon longitude missing")

    pc = _PanchangCache(lat, lon, panchang_fn)
    gand = NAKSHATRAS[n_idx] in GAND_MOOL
    return {
        "dob": dob,
        "moon": {"nakshatra": NAKSHATRAS[n_idx], "nakshatra_hi": NAKSHATRAS_HI[n_idx], "index": n_idx, "pada": pada,
                 "sign": SIGNS[moon_sign], "sign_hi": SIGNS_HI[moon_sign], "sign_index": moon_sign,
                 "lord": _nakshatra_lord(n_idx)},
        "lagna": {"sign": SIGNS[lagna_sign], "sign_hi": SIGNS_HI[lagna_sign]},
        "naamakshar": {"en": SYLLABLES[n_idx][pada - 1], "hi": SYLLABLES_HI[n_idx][pada - 1],
                       "all_en": list(SYLLABLES[n_idx]), "all_hi": list(SYLLABLES_HI[n_idx])},
        "birth_panchang": birth_panchang(float(sun["longitude"]), float(moon["longitude"]), dob),
        "gand_mool": {"present": gand,
                      "shanti_date": gand_mool_shanti_date(birth, n_idx, pc) if gand else None},
        "dosh": _dosh_states(kundali),
        "yogs": _active_yogs(kundali),
        "planets": [{"name": p["name"], "sign": p.get("sign"), "house": p.get("house")}
                    for p in (kundali.get("Planets") or []) if p.get("name") in PLANETS_HI],
        "dasha": dasha_timeline(kundali, birth),
        "sanskar": sanskar_dates(birth, today, n_idx, moon_sign, pc, _load_rules, _score_and_reasons),
    }


_DASHA_ORDER = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]


def _nakshatra_lord(n_idx: int) -> str:
    return _DASHA_ORDER[n_idx % 9]
