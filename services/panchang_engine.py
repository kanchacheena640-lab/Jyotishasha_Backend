# services/panchang_engine.py

from datetime import datetime, timedelta
import jyotish_sky as sky
from services.sun_calc import calculate_sunrise_sunset  
from services.astro_core import _tithi_number_at
from services.astro_core import sidereal_longitudes
from services.lunar_month_engine import get_lunar_month


# --- Constants ---
NAKSHATRAS = [
    "Ashwini","Bharani","Krittika","Rohini","Mrigashira",
    "Ardra","Punarvasu","Pushya","Ashlesha","Magha",
    "Purva Phalguni","Uttara Phalguni","Hasta","Chitra",
    "Swati","Vishakha","Anuradha","Jyeshtha","Mula",
    "Purva Ashadha","Uttara Ashadha","Shravana","Dhanishta",
    "Shatabhisha","Purva Bhadrapada","Uttara Bhadrapada","Revati"
]

YOGAS = [
    "Vishkumbha","Preeti","Ayushman","Saubhagya","Shobhana",
    "Atiganda","Sukarma","Dhriti","Shoola","Ganda",
    "Vriddhi","Dhruva","Vyaghata","Harshana","Vajra",
    "Siddhi","Vyatipata","Variyan","Parigha","Shiva",
    "Siddha","Sadhya","Shubha","Shukla","Brahma",
    "Indra","Vaidhriti"
]

KARANS_REPEATING = ["Bava","Balava","Kaulava","Taitila","Garaja","Vanija","Vishti (Bhadra)"]
KARANS_FIXED = ["Shakuni","Chatushpada","Naga","Kimstughna"]

TITHI_NAMES = [
    "Pratipada","Dvitiya","Tritiya","Chaturthi","Panchami","Shashthi","Saptami","Ashtami",
    "Navami","Dashami","Ekadashi","Dvadashi","Trayodashi","Chaturdashi","Purnima",
    "Pratipada","Dvitiya","Tritiya","Chaturthi","Panchami","Shashthi","Saptami","Ashtami",
    "Navami","Dashami","Ekadashi","Dvadashi","Trayodashi","Chaturdashi","Amavasya"
]

HINDU_MONTHS = [
    "Chaitra", "Vaishakha", "Jyeshtha", "Ashadha",
    "Shravana", "Bhadrapada", "Ashwin", "Kartik",
    "Margashirsha", "Pausha", "Magha", "Phalguna"
]

RAHU_INDEX_OF_DAY = {
    0: 1,  # Monday
    1: 6,  # Tuesday 
    2: 4,  # Wednesday
    3: 5,  # Thursday
    4: 3,  # Friday
    5: 2,  # Saturday
    6: 7   # Sunday
}

# Gulika and Yamaganda: one of the 8 equal daytime parts (sunrise->sunset),
# 0-based part index by Python weekday (Monday = 0). Same convention as
# RAHU_INDEX_OF_DAY above.
GULIKA_INDEX_OF_DAY = {
    0: 5,  # Monday     (part 6)
    1: 4,  # Tuesday    (part 5)
    2: 3,  # Wednesday  (part 4)
    3: 2,  # Thursday   (part 3)
    4: 1,  # Friday     (part 2)
    5: 0,  # Saturday   (part 1)
    6: 6,  # Sunday     (part 7)
}

YAMAGANDA_INDEX_OF_DAY = {
    0: 3,  # Monday     (part 4)
    1: 2,  # Tuesday    (part 3)
    2: 1,  # Wednesday  (part 2)
    3: 0,  # Thursday   (part 1)
    4: 6,  # Friday     (part 7)
    5: 5,  # Saturday   (part 6)
    6: 4,  # Sunday     (part 5)
}

BHADRA_DESCRIPTION = {
    True: (
        "Bhadra (Vishti Karana) falls in today's Panchang day. Avoid starting auspicious work such as marriage, griha pravesh, mundan or a new venture during this period.",
        "आज के पंचांग दिवस में भद्रा (विष्टि करण) है। इस अवधि में विवाह, गृह प्रवेश, मुंडन या नया काम जैसे शुभ कार्य शुरू करने से बचें।",
    ),
    False: (
        "There is no Bhadra (Vishti Karana) between today's sunrise and tomorrow's sunrise.",
        "आज के सूर्योदय से कल के सूर्योदय तक भद्रा (विष्टि करण) नहीं है।",
    ),
}

# --- Hindi mappings (for language == "hi") ---
WEEKDAYS_HI = {
    "Monday": "सोमवार",
    "Tuesday": "मंगलवार",
    "Wednesday": "बुधवार",
    "Thursday": "गुरुवार",
    "Friday": "शुक्रवार",
    "Saturday": "शनिवार",
    "Sunday": "रविवार",
}

HINDU_MONTHS_HI = {
    "Chaitra": "चैत्र",
    "Vaishakha": "वैशाख",
    "Jyeshtha": "ज्येष्ठ",
    "Ashadha": "आषाढ़",
    "Shravana": "श्रावण",
    "Bhadrapada": "भाद्रपद",
    "Ashwin": "आश्विन",
    "Kartik": "कार्तिक",
    "Margashirsha": "मार्गशीर्ष",
    "Pausha": "पौष",
    "Magha": "माघ",
    "Phalguna": "फाल्गुन",
}

PAKSHA_HI = {
    "Shukla": "शुक्ल पक्ष",
    "Krishna": "कृष्ण पक्ष",
}

TITHI_NAMES_HI = [
    "प्रतिपदा","द्वितीया","तृतीया","चतुर्थी","पंचमी","षष्ठी","सप्तमी","अष्टमी",
    "नवमी","दशमी","एकादशी","द्वादशी","त्रयोदशी","चतुर्दशी","पूर्णिमा",
    "प्रतिपदा","द्वितीया","तृतीया","चतुर्थी","पंचमी","षष्ठी","सप्तमी","अष्टमी",
    "नवमी","दशमी","एकादशी","द्वादशी","त्रयोदशी","चतुर्दशी","अमावस्या",
]

NAKSHATRAS_HI = {
    "Ashwini": "अश्विनी",
    "Bharani": "भरणी",
    "Krittika": "कृत्तिका",
    "Rohini": "रोहिणी",
    "Mrigashira": "मृगशिरा",
    "Ardra": "आर्द्रा",
    "Punarvasu": "पुनर्वसु",
    "Pushya": "पुष्य",
    "Ashlesha": "आश्लेषा",
    "Magha": "मघा",
    "Purva Phalguni": "पूर्व फाल्गुनी",
    "Uttara Phalguni": "उत्तर फाल्गुनी",
    "Hasta": "हस्त",
    "Chitra": "चित्रा",
    "Swati": "स्वाती",
    "Vishakha": "विशाखा",
    "Anuradha": "अनुराधा",
    "Jyeshtha": "ज्येष्ठा",
    "Mula": "मूल",
    "Purva Ashadha": "पूर्वाषाढ़ा",
    "Uttara Ashadha": "उत्तराषाढ़ा",
    "Shravana": "श्रवण",
    "Dhanishta": "धनिष्ठा",
    "Shatabhisha": "शतभिषा",
    "Purva Bhadrapada": "पूर्व भाद्रपद",
    "Uttara Bhadrapada": "उत्तर भाद्रपद",
    "Revati": "रेवती",
}

YOGAS_HI = {
    "Vishkumbha": "विष्कंभ",
    "Preeti": "प्रीति",
    "Ayushman": "आयुष्मान",
    "Saubhagya": "सौभाग्य",
    "Shobhana": "शोभन",
    "Atiganda": "अतिगंड",
    "Sukarma": "सुकर्मा",
    "Dhriti": "धृति",
    "Shoola": "शूल",
    "Ganda": "गंड",
    "Vriddhi": "वृद्धि",
    "Dhruva": "ध्रुव",
    "Vyaghata": "व्याघात",
    "Harshana": "हर्षण",
    "Vajra": "वज्र",
    "Siddhi": "सिद्धि",
    "Vyatipata": "व्यतीपात",
    "Variyan": "वरियन",
    "Parigha": "परिघ",
    "Shiva": "शिव",
    "Siddha": "सिद्ध",
    "Sadhya": "साध्य",
    "Shubha": "शुभ",
    "Shukla": "शुक्ल",
    "Brahma": "ब्रह्म",
    "Indra": "इन्द्र",
    "Vaidhriti": "वैधृति",
}

KARAN_HI = {
    "Bava": "बव",
    "Balava": "बालव",
    "Kaulava": "कौलव",
    "Taitila": "तैतिल",
    "Garaja": "गरज",
    "Vanija": "वणिज",
    "Vishti (Bhadra)": "विष्टि (भद्रा)",
    "Shakuni": "शकुनी",
    "Chatushpada": "चतुष्पद",
    "Naga": "नाग",
    "Kimstughna": "किंस्तुघ्न",
    "Unknown": "अज्ञात",
}

PANCHAK_MSG_HI = {
    True: "⚠️ पंचक काल सक्रिय – निर्माण, यात्रा और अंतिम संस्कार से बचें।",
    False: "✅ आज पंचक नहीं है।",
}

# --- Chaughadiya constants ---
CHAUGHADIYA_DAY = {
    "Sunday":    ["Udveg", "Chal", "Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg"],
    "Monday":    ["Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Chal", "Labh", "Amrit"],
    "Tuesday":   ["Rog", "Udveg", "Chal", "Labh", "Amrit", "Kaal", "Shubh", "Rog"],
    "Wednesday": ["Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Chal", "Labh"],
    "Thursday":  ["Shubh", "Rog", "Udveg", "Chal", "Labh", "Amrit", "Kaal", "Shubh"],
    "Friday":    ["Chal", "Labh", "Amrit", "Kaal", "Shubh", "Rog", "Udveg", "Chal"],
    "Saturday":  ["Kaal", "Shubh", "Rog", "Udveg", "Chal", "Labh", "Amrit", "Kaal"],
}
# The night runs in another order than the day; this is not the day's list moved by one.
CHAUGHADIYA_NIGHT = {
    "Sunday":    ["Shubh", "Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg", "Shubh"],
    "Monday":    ["Chal", "Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Chal"],
    "Tuesday":   ["Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Chal", "Rog", "Kaal"],
    "Wednesday": ["Udveg", "Shubh", "Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg"],
    "Thursday":  ["Amrit", "Chal", "Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit"],
    "Friday":    ["Rog", "Kaal", "Labh", "Udveg", "Shubh", "Amrit", "Chal", "Rog"],
    "Saturday":  ["Labh", "Udveg", "Shubh", "Amrit", "Chal", "Rog", "Kaal", "Labh"],
}
SHUBH_CHAUGHADIYA = {"Amrit", "Shubh", "Labh"}

# --- Chaughadiya Hindi mapping ---
CHAUGHADIYA_HI = {
    "Amrit": "अमृत",
    "Shubh": "शुभ",
    "Labh": "लाभ",
    "Chal": "चल",
    "Rog": "रोग",
    "Kaal": "काल",
    "Udveg": "उद्वेग",
}
CHAUGHADIYA_NATURE_HI = {
    "shubh": "शुभ",
    "ashubh": "अशुभ",
}

# --- Output time zone (Dec 2026: Panchang for cities outside India) ---
# Every calculation below stays in IST instants. Only the printed clock
# times are converted when calculate_panchang() is given a `tz`.
from zoneinfo import ZoneInfo as _ZoneInfo
_IST_ZONE = _ZoneInfo("Asia/Kolkata")


def _fmt(dt, fmt, out_tz=None):
    if out_tz is None:
        return dt.strftime(fmt)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_IST_ZONE)
    return dt.astimezone(out_tz).strftime(fmt)


# --- Utility conversions ---
def _to_ut_julday(dt_ist):
    utc = dt_ist - timedelta(hours=5, minutes=30)
    return sky.julian_day(
        utc.year,
        utc.month,
        utc.day,
        utc.hour + utc.minute / 60 + utc.second / 3600,
    )

# --- Panchang limbs ---
def _tithi_from_longitudes(sun, moon):
    diff = (moon - sun) % 360
    num = int(diff // 12) + 1
    paksha = "Shukla" if num <= 15 else "Krishna"
    return num, paksha, TITHI_NAMES[num - 1]

def _nakshatra_from_moon(moon):
    span = 360.0 / 27.0
    idx = int(moon // span)
    pada = int(((moon % span) // (span / 4.0)) + 1)
    return NAKSHATRAS[idx], idx + 1, pada

def _nakshatra_number_at(dt_ist):
    """
    Returns nakshatra number (1–27) at given IST datetime.
    """
    sun, moon = sidereal_longitudes(dt_ist)
    span = 360.0 / 27.0
    idx = int(moon // span)
    return idx + 1

def _yoga_from_lons(sun, moon):
    total = (sun + moon) % 360
    idx = int(total // (360 / 27))
    return YOGAS[idx], idx + 1

def _karan_from_tithi(tithi_num):
    if tithi_num < 1 or tithi_num > 30:
        return "Unknown", -1
    slot = (tithi_num * 2) - 1
    if slot < 57:
        return KARANS_REPEATING[slot % 7], slot
    return KARANS_FIXED[min(slot - 57, 3)], slot

def _approx_hindu_month(date_or_dt):
    if isinstance(date_or_dt, datetime):
        dt = date_or_dt
    else:
        dt = datetime(date_or_dt.year, date_or_dt.month, date_or_dt.day, 12)

    jd_ut = _to_ut_julday(dt)
    sun_long = sky.sidereal_longitude(jd_ut, sky.SUN)
    idx = int((sun_long // 30) % 12)
    return HINDU_MONTHS[idx]

# -------------------------------
# DAY WINDOW NORMALIZER (KEEP THIS)
# -------------------------------
def _normalize_day_window(sunrise, sunset):
    if sunset <= sunrise:
        sunset = sunset + timedelta(days=1)
    return sunrise, sunset

# -------------------------------
# CHAUGHADIYA (KEEP IN MIDDLE; DO NOT MOVE BELOW USE)
# -------------------------------
def _divide_into_8(start, end):
    slot = (end - start) / 8
    return [(start + i * slot, start + (i + 1) * slot) for i in range(8)]

def _calculate_chaughadiya(date, sunrise, sunset, language="en", out_tz=None):
    sunrise, sunset = _normalize_day_window(sunrise, sunset)
    weekday = date.strftime("%A")

    # Day
    day_slots = _divide_into_8(sunrise, sunset)
    day_names = CHAUGHADIYA_DAY[weekday]

    # Night
    next_sunrise = sunrise + timedelta(days=1)
    night_slots = _divide_into_8(sunset, next_sunrise)
    night_names = CHAUGHADIYA_NIGHT[weekday]

    def pack(slots, names):
        out = []
        for (s, e), name in zip(slots, names):
            nature = "shubh" if name in SHUBH_CHAUGHADIYA else "ashubh"
            out.append({
                "name": name if language == "en" else CHAUGHADIYA_HI.get(name, name),
                "name_en": name,
                "nature": nature if language == "en" else CHAUGHADIYA_NATURE_HI[nature],
                "nature_en": nature,
                "start": _fmt(s, "%H:%M", out_tz),
                "end": _fmt(e, "%H:%M", out_tz),
            })
        return out

    return {
        "day": pack(day_slots, day_names),
        "night": pack(night_slots, night_names),
    }

# ✅ --- Use imported sunrise/sunset instead of formula ---
def _rahu_kaal(date, sunrise, sunset):
    sunrise, sunset = _normalize_day_window(sunrise, sunset)

    day_len = (sunset - sunrise).total_seconds()
    slot = day_len / 8.0
    idx = RAHU_INDEX_OF_DAY[sunrise.weekday()]

    start = sunrise + timedelta(seconds=slot * idx)
    return start, start + timedelta(seconds=slot)

def _day_part(sunrise, sunset, index_of_day):
    """One of the 8 equal daytime parts, chosen by weekday (Gulika, Yamaganda)."""
    sunrise, sunset = _normalize_day_window(sunrise, sunset)
    slot = (sunset - sunrise).total_seconds() / 8.0
    start = sunrise + timedelta(seconds=slot * index_of_day[sunrise.weekday()])
    return start, start + timedelta(seconds=slot)


def _gulika_kaal(sunrise, sunset):
    return _day_part(sunrise, sunset, GULIKA_INDEX_OF_DAY)


def _yamaganda(sunrise, sunset):
    return _day_part(sunrise, sunset, YAMAGANDA_INDEX_OF_DAY)


def _abhijit(sunrise, sunset):
    sunrise, sunset = _normalize_day_window(sunrise, sunset)

    day_duration = sunset - sunrise

    # 1/15th of day duration
    muhurta_duration = day_duration / 15

    # solar noon (midpoint)
    solar_noon = sunrise + ((sunset - sunrise) / 2)

    start = solar_noon - (muhurta_duration / 2)
    end = solar_noon + (muhurta_duration / 2)

    return start, end

def _brahma_muhurta(sunrise):
    """
    Brahma Muhurta:
    Starts 1h 36m before sunrise, lasts 48 minutes
    """
    start = sunrise - timedelta(minutes=96)
    end = start + timedelta(minutes=48)
    return start, end

def _scan_for_change(t0, t1, step_min=30):
    base = _tithi_number_at(t0)
    step = timedelta(minutes=step_min)
    t = t0 + step
    while t <= t1:
        if _tithi_number_at(t) != base:
            return t - step, t
        t += step
    return None

def _binary_change(t0, t1):
    base = _tithi_number_at(t0)
    for _ in range(24):
        mid = t0 + (t1 - t0) / 2
        if _tithi_number_at(mid) == base:
            t0 = mid
        else:
            t1 = mid
    return t1

def _binary_nakshatra_change(t0, t1):
    base = _nakshatra_number_at(t0)
    for _ in range(24):
        mid = t0 + (t1 - t0) / 2
        if _nakshatra_number_at(mid) == base:
            t0 = mid
        else:
            t1 = mid
    return t1

def _nakshatra_transition_times(start_dt, end_dt, step_min=30):
    """
    Returns exact IST datetimes when nakshatra changes
    between sunrise_today → sunrise_tomorrow.
    """

    transitions = []

    step = timedelta(minutes=step_min)
    t0 = start_dt
    t1 = t0 + step

    while t0 < end_dt:

        if t1 > end_dt:
            t1 = end_dt

        n0 = _nakshatra_number_at(t0)
        n1 = _nakshatra_number_at(t1)

        if n1 != n0:
            exact = _binary_nakshatra_change(t0, t1)
            transitions.append(exact)

            # move slightly forward to avoid double-detection
            t0 = exact + timedelta(minutes=1)
            t1 = t0 + step
            continue

        t0 = t1
        t1 = t1 + step

    return transitions

def _karan_slot_at(dt_ist):
    """Karan slot 1..60 (each = 6 degrees of Moon-Sun elongation)."""
    sun, moon = sidereal_longitudes(dt_ist)
    diff = (moon - sun) % 360.0
    return min(int(diff // 6.0) + 1, 60)


def _karan_name_for_slot(slot):
    """Standard karan cycle: slot 1 Kimstughna; slots 2..57 the 7 movable
    karans 8 times (Bava ... Vishti); 58 Shakuni, 59 Chatushpada, 60 Naga."""
    if slot == 1:
        return "Kimstughna"
    if 2 <= slot <= 57:
        return KARANS_REPEATING[(slot - 2) % 7]
    if slot == 58:
        return "Shakuni"
    if slot == 59:
        return "Chatushpada"
    if slot == 60:
        return "Naga"
    return "Unknown"


def _is_vishti_slot(slot):
    return _karan_name_for_slot(slot) == "Vishti (Bhadra)"


def _karan_at(dt_ist):
    """
    Exact Karan at specific IST datetime.
    Used for festival-level precision (Holika Dahan etc).
    """
    slot = _karan_slot_at(dt_ist)
    return _karan_name_for_slot(slot), slot


def _binary_karan_change(t0, t1):
    base = _karan_slot_at(t0)
    for _ in range(24):
        mid = t0 + (t1 - t0) / 2
        if _karan_slot_at(mid) == base:
            t0 = mid
        else:
            t1 = mid
    return t1


def _bhadra_periods(start_dt, end_dt, step_min=30):
    """Vishti (Bhadra) karan spans that overlap [start_dt, end_dt), clipped
    to that window. Returns [(start, end, starts_before_window, ends_after_window)].
    A karan lasts ~9-13 h, so a 30 min scan cannot skip one."""
    step = timedelta(minutes=step_min)
    periods = []
    cur_start = start_dt
    cur_slot = _karan_slot_at(start_dt)
    t = start_dt
    while t < end_dt:
        nxt = min(t + step, end_dt)
        slot = _karan_slot_at(nxt)
        if slot != cur_slot:
            change = _binary_karan_change(t, nxt)
            if _is_vishti_slot(cur_slot):
                periods.append((cur_start, change, cur_start == start_dt, False))
            cur_start, cur_slot = change, _karan_slot_at(change)
        t = nxt
    if _is_vishti_slot(cur_slot):
        periods.append((cur_start, end_dt, cur_start == start_dt, True))
    return periods


def _bhadra_info(sunrise, sunrise_tomorrow, language, out_tz=None):
    """Bhadra for the Panchang day (sunrise to next sunrise). Shape matches
    what the website's /bhadra page already reads (is_bhadra, bhadra_start,
    bhadra_end, description, description_hi), plus every period."""
    periods = _bhadra_periods(sunrise, sunrise_tomorrow)
    fmt = "%Y-%m-%d %H:%M"
    is_bhadra = bool(periods)
    desc_en, desc_hi = BHADRA_DESCRIPTION[is_bhadra]
    info = {
        "is_bhadra": is_bhadra,
        "description": desc_en,
        "description_hi": desc_hi,
        "periods": [
            {
                "start": _fmt(s, fmt, out_tz),
                "end": _fmt(e, fmt, out_tz),
                "starts_before_sunrise": before,
                "continues_after_next_sunrise": after,
            }
            for s, e, before, after in periods
        ],
    }
    if is_bhadra:
        info["bhadra_start"] = _fmt(periods[0][0], fmt, out_tz)
        info["bhadra_end"] = _fmt(periods[0][1], fmt, out_tz)
    return info

def _tithi_start_end_ist(sunrise_dt):
    """
    True Vedic-day tithi window:
    - base tithi at sunrise
    - start = exact previous change (search backward)
    - end   = exact next change (search forward)
    """
    base = _tithi_number_at(sunrise_dt)

    # --- find START (backward bracket) ---
    step = timedelta(minutes=30)
    t1 = sunrise_dt
    t0 = t1 - step
    # search up to ~36h back safely
    for _ in range(72):
        if _tithi_number_at(t0) != base:
            start = _binary_change(t0, t1)   # boundary between t0..t1
            break
        t1 = t0
        t0 = t0 - step
    else:
        start = sunrise_dt  # fallback (rare)

    # --- find END (forward bracket) ---
    t0 = sunrise_dt
    t1 = t0 + step
    # search up to ~36h forward safely
    for _ in range(72):
        if _tithi_number_at(t1) != base:
            end = _binary_change(t0, t1)
            break
        t0 = t1
        t1 = t1 + step
    else:
        end = sunrise_dt + timedelta(hours=24)  # fallback

    return start, end, base

# -------------------------------
# KSHAYA / VRIDDHI DETECTION
# -------------------------------
def _count_tithi_transitions(start_dt, end_dt):
    """
    Count how many tithi transitions happen
    between sunrise_today → sunrise_tomorrow
    """
    current_tithi = _tithi_number_at(start_dt)
    transitions = 0

    step = timedelta(minutes=10)
    check_dt = start_dt + step

    while check_dt <= end_dt:
        tithi_now = _tithi_number_at(check_dt)

        if tithi_now != current_tithi:
            transitions += 1
            current_tithi = tithi_now

        check_dt += step

    return transitions

# -------------------------------
# MULTI-TRANSITION EXTRACTOR (Exact IST times)
# -------------------------------
def _tithi_transition_times(start_dt, end_dt, step_min=20):
    """
    Returns a list of exact IST datetimes when tithi changes occur
    between start_dt -> end_dt (sunrise to next sunrise).
    Uses coarse scan + binary refine.
    """
    transitions = []
    base = _tithi_number_at(start_dt)

    step = timedelta(minutes=step_min)
    t0 = start_dt
    t1 = t0 + step

    while t0 < end_dt:
        if t1 > end_dt:
            t1 = end_dt

        t0_tithi = _tithi_number_at(t0)
        t1_tithi = _tithi_number_at(t1)

        # change detected in this bracket
        if t1_tithi != t0_tithi:
            # exact boundary
            exact = _binary_change(t0, t1)
            transitions.append(exact)

            # move just after boundary to avoid re-detecting same transition
            t0 = exact + timedelta(minutes=1)
            t1 = t0 + step
            continue

        t0 = t1
        t1 = t1 + step

    return transitions


def _build_tithi_segments(sunrise_today, sunrise_tomorrow, out_tz=None):
    """
    Build continuous tithi segments within sunrise_today -> sunrise_tomorrow.
    Each segment has tithi_number + start/end IST timestamps.
    Works for normal, vriddhi, kshaya.
    """
    times = _tithi_transition_times(sunrise_today, sunrise_tomorrow, step_min=20)
    points = [sunrise_today] + times + [sunrise_tomorrow]

    segments = []
    for i in range(len(points) - 1):
        seg_start = points[i]
        seg_end = points[i + 1]

        # sample inside segment (safe midpoint) to get tithi number
        mid = seg_start + (seg_end - seg_start) / 2
        tnum = _tithi_number_at(mid)

        segments.append({
            "number": int(tnum),
            "name_en": TITHI_NAMES[int(tnum) - 1],
            "start_ist": _fmt(seg_start, "%Y-%m-%d %H:%M", out_tz),
            "end_ist": _fmt(seg_end, "%Y-%m-%d %H:%M", out_tz),
        })

    return times, segments

# --- Final Public API ---
def calculate_panchang(date, lat, lon, language="en", ref_dt_ist=None, tz=None):
    """tz: optional IANA zone (e.g. "America/New_York") for places outside
    India. `date` is then that zone's calendar date and every printed time
    is that zone's clock time (keys keep their *_ist names for
    compatibility; the response's "timezone" says which zone they are in).
    Default (tz=None): unchanged IST output."""
    language = (language or "en").lower()
    if language not in ("en", "hi"):
        language = "en"
    out_tz = _ZoneInfo(tz) if tz else None

    sunrise, sunset = calculate_sunrise_sunset(date, lat, lon, tz=tz)

    ref = ref_dt_ist or sunrise
    sun, moon = sidereal_longitudes(ref)
    t_num, paksha, t_name = _tithi_from_longitudes(sun, moon)
    n_name, n_idx, n_pada = _nakshatra_from_moon(moon)
    y_name, y_idx = _yoga_from_lons(sun, moon)
    k_name, k_slot = _karan_at(ref)

    # ✅ Chaughadiya derived from sunrise/sunset + weekday
    chaughadiya = _calculate_chaughadiya(date, sunrise, sunset, language, out_tz)

    rahu_s, rahu_e = _rahu_kaal(date, sunrise, sunset)
    gulika_s, gulika_e = _gulika_kaal(sunrise, sunset)
    yama_s, yama_e = _yamaganda(sunrise, sunset)
    abhi_s, abhi_e = _abhijit(sunrise, sunset)
    brahma_s, brahma_e = _brahma_muhurta(sunrise)
    t_start, t_end, t_num_at_sunrise = _tithi_start_end_ist(sunrise)

    # --- Kshaya / Vriddhi Detection (exact transitions + segments) ---
    sunrise_tomorrow, _ = calculate_sunrise_sunset(date + timedelta(days=1), lat, lon, tz=tz)

    if sunrise_tomorrow is None:
        print(
            f"WARNING: Sunrise missing for {date + timedelta(days=1)}"
        )

        sunrise_tomorrow = (
            sunrise + timedelta(days=1)
        )
    
    # ---- TEMP SANITY TEST (remove later) ----

    transition_times, tithi_segments = _build_tithi_segments(sunrise, sunrise_tomorrow, out_tz)
    transition_count = len(transition_times)

    bhadra = _bhadra_info(sunrise, sunrise_tomorrow, language, out_tz)

    is_kshaya = (transition_count >= 2)
    is_vriddhi = (transition_count == 0)

    # Panchak = Moon in Kumbha/Meena (300-360 deg): Dhanishta padas 3-4 through Revati.
    # Dhanishta padas 1-2 lie in Makara and are not Panchak.
    PANCHAK_NAKSHATRAS = ["Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada", "Revati"]
    is_panchak = n_name in PANCHAK_NAKSHATRAS and not (n_name == "Dhanishta" and n_pada < 3)

    month_name_en = get_lunar_month(ref)
    # FIX: lunar_month_engine returns dict
    if isinstance(month_name_en, dict):
        month_name_en = month_name_en.get("name", "")
    
    weekday_en = date.strftime("%A")

    weekday_val = WEEKDAYS_HI.get(weekday_en, weekday_en) if language == "hi" else weekday_en
    month_name_val = HINDU_MONTHS_HI.get(month_name_en, month_name_en) if language == "hi" else month_name_en
    tithi_name_val = t_name if language == "en" else TITHI_NAMES_HI[t_num - 1]
    paksha_val = paksha if language == "en" else PAKSHA_HI.get(paksha, paksha)
    nakshatra_name_val = n_name if language == "en" else NAKSHATRAS_HI.get(n_name, n_name)
    yoga_name_val = y_name if language == "en" else YOGAS_HI.get(y_name, y_name)
    karan_name_val = k_name if language == "en" else KARAN_HI.get(k_name, k_name)

    if language == "hi":
        panchak_message_val = PANCHAK_MSG_HI[is_panchak]
        panchak_nakshatra_val = NAKSHATRAS_HI.get(n_name, n_name) if is_panchak else None
    else:
        panchak_message_val = (
            "⚠️ Panchak Kaal in effect – avoid construction, travel, and cremation."
            if is_panchak else "✅ No Panchak today."
        )
        panchak_nakshatra_val = n_name if is_panchak else None

    return {
        "language": language,
        "date": date.strftime("%Y-%m-%d"),
        "weekday": weekday_val,
        "month_name": month_name_val,

        "tithi": {
            "number": t_num,
            "name": tithi_name_val,
            "paksha": paksha_val,
            "start_ist": _fmt(t_start, "%Y-%m-%d %H:%M", out_tz),
            "end_ist": _fmt(t_end, "%Y-%m-%d %H:%M", out_tz),
        },

        "tithi_special": {
            "kshaya": is_kshaya,
            "vriddhi": is_vriddhi,
            "transition_count": transition_count,

            # Sunrise-level validation (critical for festival engine)
            "sunrise_tithi_number": int(_tithi_number_at(sunrise)),
            "next_sunrise_tithi_number": int(_tithi_number_at(sunrise_tomorrow)),

            # Exact boundary times
            "transition_times_ist": [
                _fmt(t, "%Y-%m-%d %H:%M", out_tz) for t in transition_times
            ],

            # Full sunrise→next sunrise segments
            "segments": tithi_segments,
        },

        "nakshatra": {
            "name": nakshatra_name_val,
            "index": n_idx,
            "pada": n_pada,
        },
        "yoga": {"name": yoga_name_val, "index": y_idx},
        "karan": {"name": karan_name_val, "slot": k_slot},
        "panchak": {
            "active": is_panchak,
            "nakshatra": panchak_nakshatra_val,
            "message": panchak_message_val,
        },
        "sunrise": _fmt(sunrise, "%H:%M", out_tz),
        "sunset": _fmt(sunset, "%H:%M", out_tz),
        "rahu_kaal": {
            "start": _fmt(rahu_s, "%H:%M", out_tz),
            "end": _fmt(rahu_e, "%H:%M", out_tz),
        },
        "abhijit_muhurta": {
            "start": _fmt(abhi_s, "%H:%M", out_tz),
            "end": _fmt(abhi_e, "%H:%M", out_tz),
        },
        # Additive: website /gulika-kaal, /yamaganda and /bhadra already read these keys.
        "gulika_kaal": {
            "start": _fmt(gulika_s, "%H:%M", out_tz),
            "end": _fmt(gulika_e, "%H:%M", out_tz),
        },
        "yamaganda": {
            "start": _fmt(yama_s, "%H:%M", out_tz),
            "end": _fmt(yama_e, "%H:%M", out_tz),
        },
        "bhadra": bhadra,
        "ayanamsa": "Lahiri",
        "timezone": tz or "Asia/Kolkata",
        # The place's clock on this day (noon: past any clock change), in minutes ahead of UTC.
        "utc_offset_minutes": int(datetime(date.year, date.month, date.day, 12, tzinfo=out_tz or _IST_ZONE).utcoffset().total_seconds() // 60),

        # ✅ New non-breaking field
        "chaughadiya": chaughadiya,

        "brahma_muhurta": {
            "start": _fmt(brahma_s, "%H:%M", out_tz),
            "end": _fmt(brahma_e, "%H:%M", out_tz),
        },
    }

def today_and_tomorrow(lat, lon, language="en", tz=None):
    language = (language or "en").lower()
    if language not in ("en", "hi"):
        language = "en"

    # tz given: "today" is that zone's date (a US city's today, not India's).
    today = datetime.now(_ZoneInfo(tz)).date() if tz else datetime.now().date()
    return {
        "selected_date": calculate_panchang(today, lat, lon, language, tz=tz),
        "next_date": calculate_panchang(today + timedelta(days=1), lat, lon, language, tz=tz),
    }

def panchang_range(start_date, end_date, lat, lon, language="en"):
    language = (language or "en").lower()
    if language not in ("en", "hi"):
        language = "en"

    out = []
    d = start_date
    while d <= end_date:
        out.append(calculate_panchang(d, lat, lon, language))
        d += timedelta(days=1)
    return out
