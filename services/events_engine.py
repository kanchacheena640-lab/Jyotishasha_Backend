# services/events_engine.py

from datetime import datetime, timedelta
from services.panchang_engine import calculate_panchang, _tithi_number_at, _tithi_start_end_ist
from services.sun_calc import calculate_sunrise_sunset
from services.moon_calc import get_moon_rise_set
from services.lunar_month_engine import get_shivratri_type
from services.place_time import IST



def parse_datetime_safe(dt_str):
    if not dt_str:
        return None

    dt_str = str(dt_str).strip()

    # 🔥 FIX corrupt patterns
    dt_str = dt_str.replace("  ", " ")
    dt_str = dt_str.replace("20 026", "2026")
    dt_str = dt_str.replace("22026", "2026")
    dt_str = dt_str.replace(" 5-", "-")

    formats = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d%H:%M",
        "%Y-%m-%d %H:%M:%S"
    ]

    for fmt in formats:
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue

    return None


# ==========================================================
# OBSERVANCE-DAY HELPERS (Purnima, Shukla Chaturthi)
# ==========================================================

_FMT = "%Y-%m-%d %H:%M"


def _naive(dt):
    return dt.replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt


def _tithi_span_in_day(panchang_data, target):
    """(start, end, is_first_segment, is_last_segment) of the `target` tithi that
    falls inside this Vedic day (sunrise -> next sunrise), taken from the
    Panchang's own tithi segments; None if the tithi does not occur in this day."""
    segments = (panchang_data.get("tithi_special") or {}).get("segments") or []
    for i, seg in enumerate(segments):
        try:
            number = int(seg.get("number", 0))
        except (TypeError, ValueError):
            continue
        if number != target:
            continue
        a = datetime.strptime(seg["start_ist"], _FMT)
        b = datetime.strptime(seg["end_ist"], _FMT)
        start, end, _ = _tithi_start_end_ist(a + (b - a) / 2)
        return _naive(start), _naive(end), i == 0, i == len(segments) - 1
    return None


def _day_bounds(day, panchang_data, lat, lon, offset):
    """(sunrise, sunset) naive IST of `day + offset`: exact when lat/lon are
    known, otherwise this day's Panchang sunrise/sunset shifted by whole days."""
    target = day + timedelta(days=offset)
    if lat is not None and lon is not None:
        sunrise, sunset = calculate_sunrise_sunset(target, lat, lon)
        if sunrise and sunset:
            return _naive(sunrise), _naive(sunset)
    shift = timedelta(days=offset)
    sunrise = datetime.strptime(f"{day} {panchang_data['sunrise']}", _FMT)
    sunset = datetime.strptime(f"{day} {panchang_data['sunset']}", _FMT)
    return sunrise + shift, sunset + shift


def _overlap_seconds(a, b, c, d):
    return max(0.0, (min(b, d) - max(a, c)).total_seconds())


# ==========================================================
# PRADOSH DETECTOR
# ==========================================================

def get_pradosh_details(panchang_data):
    try:
        sunset_time = panchang_data.get("sunset")
        date_str = panchang_data.get("date")

        if not (sunset_time and date_str):
            return None

        # Create sunset datetime
        sunset_dt = datetime.strptime(
            f"{date_str} {sunset_time}",
            "%Y-%m-%d %H:%M"
        )

        # 🔥 Get tithi at sunset (NOT noon)
        tithi_at_sunset = _tithi_number_at(sunset_dt)

        if tithi_at_sunset not in (13, 28):
            return None

        paksha = "Shukla" if tithi_at_sunset <= 15 else "Krishna"

        name_en = f"{paksha} Pradosh Vrat"
        name_hi = "शुक्ल प्रदोष व्रत" if paksha == "Shukla" else "कृष्ण प्रदोष व्रत"

        return {
            "type": "pradosh",
            "name_en": name_en,
            "name_hi": name_hi,
            "slug": "pradosh-vrat",
            "date": datetime.strptime(date_str, "%Y-%m-%d").strftime("%Y-%m-%d"),
            "paksha": paksha,
            "sunset_time": sunset_time,
            "tithi_at_sunset": tithi_at_sunset,
        }

    except Exception as e:
        print(f"❌ Error in {__name__}: {str(e)}")
        return None


def find_next_pradosh(start_date, lat, lon, language="en", days_ahead=45):
    """
    Next Pradosh strictly AFTER start_date within days_ahead, from the
    documented engine (services/pradosh_engine.py: maximum Trayodashi overlap
    with sunset + 1/5 of the night). Used by the notification scheduler
    (event_master) and /api/events/home-upcoming.

    Output keeps the legacy item shape and the legacy name_en/name_hi
    ("Shukla/Krishna Pradosh Vrat") so stored AstroEvent rows keep the same
    (name, date, type) de-duplication key. `meta` (type + slug) lets
    event_resolver point notifications at the live /panchang/pradosh page.
    Unresolved Trayodashi (no date) never produce an event. Unsupported
    coordinates return None instead of an IST-model guess.
    """
    from services.pradosh_engine import PradoshInputError, get_pradosh_today_next

    if isinstance(start_date, datetime):
        start_date = start_date.date()
    try:
        record = get_pradosh_today_next(on_date=start_date, latitude=lat, longitude=lon)["next"]
    except PradoshInputError:
        return None
    if not record:
        return None
    if (datetime.strptime(record["date"], "%Y-%m-%d").date() - start_date).days > days_ahead:
        return None

    paksha = record["paksha"]
    sunset_minute = datetime.fromisoformat(record["sunset"]).replace(second=0, microsecond=0)
    return {
        "type": "pradosh",
        "name_en": f"{paksha['en']} Pradosh Vrat",
        "name_hi": f"{paksha['hi']} प्रदोष व्रत",
        "slug": "pradosh-vrat",
        "date": record["date"],
        "paksha": paksha["en"],
        "sunset_time": sunset_minute.strftime("%H:%M"),
        "tithi_at_sunset": _tithi_number_at(sunset_minute.astimezone(IST).replace(tzinfo=None)),
        "vrat_name_en": record["name"]["en"],
        "vrat_name_hi": record["name"]["hi"],
        "puja_muhurat": record["puja_muhurat"],
        "meta": {"type": "pradosh", "slug": "pradosh-vrat"},
    }

# ==========================================================
# SANKASHTI CHATURTHI DETECTOR
# ==========================================================

def get_sankashti_details(panchang_data, lat, lon):

    try:
        date_str = panchang_data.get("date")
        # 🔥 SAFE FIX
        date_str = str(date_str).replace("20   026", "2026").replace("20 026", "2026")
        
        if not date_str:
            return None 

        event_date = datetime.strptime(date_str, "%Y-%m-%d")

        # 1️⃣ Get Moonrise (IST)
        moon_data = get_moon_rise_set(event_date, lat, lon)
        if not moon_data:
            return None

        moonrise_str = moon_data.get("moonrise")
        if not moonrise_str:
            return None

        moonrise_dt = datetime.strptime(
            f"{date_str} {moonrise_str}",
            "%Y-%m-%d %I:%M %p"
        )

        # 2️⃣ Directly check Tithi at moonrise (NO manual UT conversion)
        tithi_at_moonrise = _tithi_number_at(moonrise_dt)

        # Krishna Chaturthi = 19
        if tithi_at_moonrise != 19:
            return None

        vrat_date = moonrise_dt.date()

        return {
            "type": "sankashti",
            "date": vrat_date.strftime("%Y-%m-%d"),
            "moonrise_time": moonrise_dt.strftime("%H:%M"),
            "paran_time": moonrise_dt.strftime("%H:%M"),
            "is_angaraki": vrat_date.weekday() == 1,
        }

    except Exception as e:
        print(f"❌ Error in {__name__}: {str(e)}")
        return None


# ==========================================================
# FIND NEXT SANKASHTI
# ==========================================================

def find_next_sankashti(start_date, lat, lon, language="en", days_ahead=45):

    for i in range(1, days_ahead + 1):
        check_date = start_date + timedelta(days=i)

        panchang = calculate_panchang(check_date, lat, lon, language)

        sankashti = get_sankashti_details(panchang, lat, lon)

        if sankashti:
            return sankashti

    return None

# ==========================================================
# AMAVASYA DETECTOR
# ==========================================================

def get_amavasya_details(panchang_data):
    try:
        t = panchang_data.get("tithi") or {}

        # 🔥 Safe int conversion
        try:
            tithi_number = int(t.get("number", 0))
        except (TypeError, ValueError):
            return None

        if tithi_number != 30:
            return None

        date_str = panchang_data.get("date")
        if not date_str:
            return None

        weekday = panchang_data.get("weekday")

        special_type = None
        special_name_en = None
        special_name_hi = None

        if weekday in ("Monday", "सोमवार"):
            special_type = "somvati_amavasya"
            special_name_en = "Somvati Amavasya"
            special_name_hi = "सोमवती अमावस्या"

        elif weekday in ("Saturday", "शनिवार"):
            special_type = "shani_amavasya"
            special_name_en = "Shani Amavasya"
            special_name_hi = "शनि अमावस्या"

        elif weekday in ("Tuesday", "मंगलवार"):
            special_type = "bhaum_amavasya"
            special_name_en = "Bhaum Amavasya"
            special_name_hi = "भौम अमावस्या"

        return {
            "type": "amavasya",
            "date": date_str,
            "name_en": "Amavasya",
            "name_hi": "अमावस्या",
            "slug": "amavasya",
            "tithi_start": parse_datetime_safe(t.get("start_ist")),
            "tithi_end": parse_datetime_safe(t.get("end_ist")),
            "paksha": t.get("paksha"),

            # 🔥 New optional enrichment
            "special_type": special_type,
            "special_name_en": special_name_en,
            "special_name_hi": special_name_hi,
        }

    except Exception as e:
        print(f"❌ Error in {__name__}: {str(e)}")
        return None

# ==========================================================
# FIND NEXT AMAVASYA
# ==========================================================

def find_next_amavasya(start_date, lat, lon, language="en", days_ahead=60):

    for i in range(1, days_ahead + 1):
        check_date = start_date + timedelta(days=i)

        panchang = calculate_panchang(check_date, lat, lon, language)

        amavasya = get_amavasya_details(panchang)

        if amavasya:
            return amavasya

    return None

# ==========================================================
# PURNIMA DETECTOR
# ==========================================================

def get_purnima_details(panchang_data, lat=None, lon=None):
    """Purnima day = the FIRST day whose sunrise falls in Purnima (Udaya tithi;
    when Purnima spans two sunrises, Vriddhi, only the first day counts). When
    Purnima touches no sunrise at all (Kshaya: it begins after one sunrise and
    ends before the next), it belongs to the day in which it occurs. A plain
    sunrise check skipped such months (e.g. 23 Dec 2026 -> 22 Jan 2027) and
    reported Vriddhi Purnima twice.
    This is the Purnima (full-moon) DAY. It is not the Purnima Vrat (fasting)
    day, which can fall one day earlier, on Chaturdashi, when Purnima begins by
    Madhyahna of that day; the Vrat day is not computed here.
    Validated against Drik Panchang Purnima days, New Delhi and Lucknow, 2025-2030."""
    try:
        t = panchang_data.get("tithi") or {}

        # Shukla Purnima = 15
        try:
            tithi_number = int(t.get("number", 0))
        except (TypeError, ValueError):
            return None

        date_str = panchang_data.get("date")
        if not date_str:
            return None

        if tithi_number == 15:
            tithi_start = parse_datetime_safe(t.get("start_ist"))
            tithi_end = parse_datetime_safe(t.get("end_ist"))
            paksha = t.get("paksha")
            day = datetime.strptime(date_str, "%Y-%m-%d").date()
            previous_sunrise = _day_bounds(day, panchang_data, lat, lon, -1)[0]
            if tithi_start and tithi_start <= previous_sunrise:
                return None                       # Vriddhi: the previous day owns it
        else:
            span = _tithi_span_in_day(panchang_data, 15)
            # Kshaya only: Purnima starts after this sunrise AND ends before the
            # next one; otherwise the next day's sunrise owns it.
            if not span or span[2] or span[3]:
                return None
            tithi_start = parse_datetime_safe(span[0].strftime(_FMT))
            tithi_end = parse_datetime_safe(span[1].strftime(_FMT))
            paksha = "Shukla"

        return {
            "type": "purnima",
            "date": date_str,
            "name_en": "Purnima",
            "name_hi": "पूर्णिमा",
            "slug": "purnima",
            "tithi_start": tithi_start,
            "tithi_end": tithi_end,
            "paksha": paksha,
        }

    except Exception as e:
        print(f"❌ Error in {__name__}: {str(e)}")
        return None

def find_next_purnima(start_date, lat, lon, language="en", days_ahead=60):

    for i in range(1, days_ahead + 1):
        check_date = start_date + timedelta(days=i)

        panchang = calculate_panchang(check_date, lat, lon, language)

        purnima = get_purnima_details(panchang, lat, lon)

        if purnima:
            return purnima

    return None

# ==========================================================
# VINAYAKA / GANESH CHATURTHI DETECTOR
# ==========================================================

def _chaturthi_observance_offset(panchang_data, span, lat, lon):
    """Madhyahna-vyapini rule for Shukla Chaturthi (Vinayaka / Ganesh Chaturthi):
    the day whose Madhyahna (3rd of 5 equal parts of sunrise..sunset) overlaps
    Chaturthi most (earliest on a tie); if Chaturthi touches no Madhyahna, the
    day on which it begins. Returns that day's offset from this Panchang day.
    Validated against Drik Panchang (New Delhi) Vinayaka Chaturthi, 2025-2030."""
    day = datetime.strptime(panchang_data["date"], "%Y-%m-%d").date()
    start, end = span[0], span[1]
    bounds = {k: _day_bounds(day, panchang_data, lat, lon, k) for k in (-1, 0, 1, 2)}
    best, best_overlap = None, 0.0
    for k in (-1, 0, 1):
        if _overlap_seconds(start, end, bounds[k][0], bounds[k + 1][0]) <= 0:
            continue                                   # Chaturthi is not in that Vedic day
        sunrise, sunset = bounds[k]
        length = sunset - sunrise
        overlap = _overlap_seconds(start, end, sunrise + 2 * length / 5, sunrise + 3 * length / 5)
        if overlap > best_overlap:
            best, best_overlap = k, overlap
    if best is None:
        best = -1 if start < bounds[0][0] else 0
    return best


def get_vinayaka_chaturthi_details(panchang_data, lat=None, lon=None):
    try:
        t = panchang_data.get("tithi") or {}
        try:
            tithi_number = int(t.get("number", 0))
        except (TypeError, ValueError):
            return None

        date_str = panchang_data.get("date")
        if not date_str:
            return None

        # Shukla Chaturthi = 4, observed on its Madhyahna day (not its sunrise day)
        span = _tithi_span_in_day(panchang_data, 4)
        if not span or _chaturthi_observance_offset(panchang_data, span, lat, lon) != 0:
            return None

        if tithi_number == 4:
            tithi_start = parse_datetime_safe(t.get("start_ist"))
            tithi_end = parse_datetime_safe(t.get("end_ist"))
            paksha = t.get("paksha")
        else:
            tithi_start = parse_datetime_safe(span[0].strftime(_FMT))
            tithi_end = parse_datetime_safe(span[1].strftime(_FMT))
            paksha = "Shukla"

        month = panchang_data.get("month_name")

        # 🔥 Special case: Bhadrapada Shukla Chaturthi
        if month in ("Bhadrapada", "भाद्रपद"):
            name_en = "Ganesh Chaturthi"
            name_hi = "गणेश चतुर्थी"
            slug = "ganesh-chaturthi"
        else:
            name_en = "Vinayaka Chaturthi"
            name_hi = "विनायक चतुर्थी"
            slug = "vinayaka-chaturthi"

        return {
            "type": "vinayaka_chaturthi",
            "date": date_str,
            "name_en": name_en,
            "name_hi": name_hi,
            "slug": slug,
            "tithi_start": tithi_start,
            "tithi_end": tithi_end,
            "paksha": paksha,
            "month": month,
        }

    except Exception as e:
        print(f"❌ Error in {__name__}: {str(e)}")
        return None

def find_next_vinayaka_chaturthi(start_date, lat, lon, language="en", days_ahead=60):

    for i in range(1, days_ahead + 1):
        check_date = start_date + timedelta(days=i)

        panchang = calculate_panchang(check_date, lat, lon, language)

        chaturthi = get_vinayaka_chaturthi_details(panchang, lat, lon)

        if chaturthi:
            return chaturthi

    return None

# ==========================================================
# SHIVRATRI DETECTOR (Masik + Maha)
# ==========================================================

def get_shivratri_details(panchang_data, lat, lon, language="en"):
    try:
        date_str = panchang_data.get("date")
        if not date_str:
            return None

        night_dt = datetime.strptime(f"{date_str} 23:30", "%Y-%m-%d %H:%M")

        shiv_type, lunar_month = get_shivratri_type(night_dt)

        if not shiv_type:
            return None

        tithi = panchang_data.get("tithi") or {}

        if shiv_type == "maha_shivratri":
            name_en = "Maha Shivratri"
            name_hi = "महाशिवरात्रि"
            slug = "maha-shivratri"
        else:
            name_en = "Masik Shivratri"
            name_hi = "मासिक शिवरात्रि"
            slug = "masik-shivratri"

        return {
            "type": shiv_type,
            "date": date_str,
            "name_en": name_en,
            "name_hi": name_hi,
            "slug": slug,
            "month": lunar_month,
            "tithi_start": parse_datetime_safe(tithi.get("start_ist")),
            "tithi_end": parse_datetime_safe(tithi.get("end_ist")),
        }

    except Exception as e:
        print(f"❌ Error in {__name__}: {str(e)}")
        return None


def find_next_shivratri(start_date, lat, lon, language="en", days_ahead=90):
    for i in range(1, days_ahead + 1):
        check_date = start_date + timedelta(days=i)
        p = calculate_panchang(check_date, lat, lon, language)
        hit = get_shivratri_details(p, lat, lon, language)
        if hit:
            return hit
    return None
