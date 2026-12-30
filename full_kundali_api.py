from flask import Flask, request, jsonify
import jyotish_sky as sky
from datetime import datetime, timedelta
# T3 -- canonical birthplace-local -> UTC conversion (Foreign Birth
# Timezone Correctness project). Replaces the hardcoded IST (-05:30)
# assumption previously used directly in this file. See
# services/birth_timezone_resolver.py for the full contract; this file
# never catches BirthTimezoneError -- an unresolvable/ambiguous/
# nonexistent birth local time propagates uncaught rather than
# silently falling back to IST.
from services.birth_timezone_resolver import resolve_birth_utc_datetime
from services.zodiac_service import get_zodiac_traits  # already imported
from services.grah_dasha_finder import get_grah_dasha_block
from services.planet_overview_logic import get_planet_overview
from services.mangalik_dosh_logic import build_manglik_dosh
from services.kaalsarp_dosh_logic import generate_kaalsarp_dosh_report
from services.sadhesati_report_generator import generate_sadhesati_report
from services.budh_aditya import evaluate_budh_aditya_from_planets
from services.chandra_mangal import evaluate_chandra_mangal_from_planets
from services.adhi_rajyog import evaluate_adhi_rajyog_from_planets
from services.dhan_yog import evaluate_dhan_yog_from_planets
from services.dharma_karmadhipati import evaluate_dharma_karmadhipati
from services.gajakesari import evaluate_gajakesari
from services.kuber_rajyog import evaluate_kuber_rajyog_from_planets
from services.lakshmi_yog import evaluate_lakshmi_yog
from services.neechbhang_rajyog import evaluate_neechbhang
from services.panch_mahapurush import evaluate_panch_mahapurush_yog
from services.parashari_rajyog import evaluate_parashari_rajyog
from services.rajya_sambandh_rajyog import evaluate_rajya_sambandh_rajyog
from services.shubh_kartari_yog import evaluate_shubh_kartari_yog
from services.vipreet_rajyog import evaluate_vipreet_rajyog
from services.gemstone_recommender import recommend_gemstone_from_lagna_9th
from services.foreign_travel import build_foreign_travel
# U4A.1 -- save_dasha_to_db() was removed from here. It was a THIRD,
# independent UserDashaTimeline writer (alongside services/
# dasha_db_filler.py and the new modules/services/dasha_timeline_
# service.py), with its own weak "skip if any row exists" dedup, its
# own hidden db.session.commit() inside a low-level function, and it
# stored start_date/end_date as raw strings rather than parsed `date`
# objects. Verified DEAD CODE before removal: it only ever ran when
# calculate_full_kundali() was called with a truthy `user_id`, and an
# exhaustive repo-wide search of every real call site (app.py,
# life_tools_report.py, every Premium Generator, every Alerts/backfill
# caller, modules/user_service.py, every test) found every single one
# passes user_id=None explicitly (or omits it, same default) -- this
# code path has never actually executed in the running application.
# Dasha persistence now has exactly ONE implementation:
# modules/services/dasha_timeline_service.py. The `user_id` parameter
# below is left in place (still accepted, still unused for persistence)
# purely for call-site signature compatibility -- removing the
# parameter itself is a separate, unrelated change this task does not
# make.

import json
import os

app = Flask(__name__)

# ----------------- CONSTANTS -----------------
SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni", "Uttara Phalguni",
    "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha",
    "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha",
    "Purva Bhadrapada", "Uttara Bhadrapada", "Revati"
]

DASHA_SEQUENCE = ['Ketu', 'Venus', 'Sun', 'Moon', 'Mars', 'Rahu', 'Jupiter', 'Saturn', 'Mercury']
DASHA_YEARS = {
    'Ketu': 7, 'Venus': 20, 'Sun': 6, 'Moon': 10,
    'Mars': 7, 'Rahu': 18, 'Jupiter': 16, 'Saturn': 19, 'Mercury': 17
}

# ----------------- HELPER FUNCTIONS -----------------
def get_nakshatra_pada(degree):
    nak_size = 13 + 1/3  # 13°20' = 13.3333 degrees
    total = degree % 360
    nak_index = int(total // nak_size)
    pada = int(((total % nak_size) / (nak_size / 4)) + 1)
    return NAKSHATRAS[nak_index], pada

# BC-1 -- classical combustion orbs (degrees from the Sun). Mercury and
# Venus use the smaller orb when retrograde.
COMBUST_ORBS = {
    'Moon': (12, 12), 'Mars': (17, 17), 'Mercury': (14, 12),
    'Jupiter': (11, 11), 'Venus': (10, 8), 'Saturn': (15, 15),
}


def is_combust(name, longitude, sun_longitude, retrograde=False):
    orbs = COMBUST_ORBS.get(name)
    if not orbs:
        return None if name in ('Rahu', 'Ketu') else False
    diff = abs((longitude - sun_longitude + 180) % 360 - 180)
    return diff <= (orbs[1] if retrograde else orbs[0])


def calculate_planet_positions(dob, tob, lat, lon):
    # T3 -- dob/tob are interpreted as LOCAL CIVIL TIME AT THE
    # BIRTHPLACE (resolved from lat/lon), not IST. utc_time is
    # timezone-aware (tzinfo=UTC); its own .year/.month/.day/.hour/
    # .minute already reflect the correct UTC calendar date -- which
    # may legitimately differ from dob's calendar date (UTC rollover)
    # for many foreign birthplaces. lat/lon are used here ONLY to
    # resolve the historical birth timezone; they are passed to
    # sky.tropical_ascendant() below UNCHANGED
    # -- timezone correction changes the astronomical instant, never
    # the customer's own birth coordinates.
    utc_time = resolve_birth_utc_datetime(dob, tob, lat, lon)

    jd_ut = sky.julian_day(utc_time.year, utc_time.month, utc_time.day,
                       utc_time.hour + utc_time.minute / 60.0)

    # jd_ut is Universal Time; jyotish_sky turns it into Terrestrial Time itself.
    tropical_lagna = sky.tropical_ascendant(jd_ut, float(lat), float(lon))
    ayanamsa = sky.ayanamsa(jd_ut)
    asc_deg = (tropical_lagna - ayanamsa) % 360
    asc_sign_index = int(asc_deg // 30)
    asc_sign = SIGNS[asc_sign_index]
    asc_nak, asc_pada = get_nakshatra_pada(asc_deg)

    house_map = {(asc_sign_index + i) % 12: i + 1 for i in range(12)}

    planets = (sky.SUN, sky.MOON, sky.MERCURY, sky.VENUS, sky.MARS, sky.JUPITER, sky.SATURN, sky.RAHU, 'Ketu')

    planet_data = []
    sun_long = sky.sidereal_longitude(jd_ut, sky.SUN)
    for name in planets:
        if name == 'Ketu':
            degree = (sky.sidereal_longitude(jd_ut, sky.RAHU) + 180) % 360
        else:
            degree = sky.sidereal_longitude(jd_ut, name)
        sign_index = int(degree // 30)
        nakshatra, pada = get_nakshatra_pada(degree)
        # BC-1 -- additive retrograde/combust flags. Rahu/Ketu are always
        # retrograde by convention and are never combust, so they get
        # None (UI shows nothing for them).
        retrograde = None if name in ('Rahu', 'Ketu') else sky.is_retrograde(jd_ut, name)
        combust = is_combust(name, degree, sun_long, bool(retrograde))

        planet_data.append({
            'name': name,
            'degree': round(degree % 30, 2),
            'sign': SIGNS[sign_index],
            'house': house_map[sign_index],
            'nakshatra': nakshatra,
            'pada': pada,
            # SNR-2B -- ADDITIVE full-precision sidereal longitude
            # (0 <= longitude < 360), the same unrounded value `degree`/
            # `sign` above are derived from. Navamsa (D9) and Darakaraka
            # need it: the rounded `degree` can misplace a planet that
            # sits within 0.01 deg of a 3deg20' Navamsa boundary. Every
            # existing field keeps its exact previous value/meaning.
            'longitude': degree % 360,
            'retrograde': retrograde,
            'combust': combust,
        })

    planet_data.append({
        'name': 'Ascendant (Lagna)',
        'degree': round(asc_deg % 30, 2),
        'sign': asc_sign,
        'house': 1,
        'nakshatra': asc_nak,
        'pada': asc_pada,
        'longitude': asc_deg,  # SNR-2B -- additive; asc_deg is already % 360
        'ayanamsa': ayanamsa,  # BC-1 -- additive; Lahiri value used for this chart
    })

    return sorted(planet_data, key=lambda x: (x['house'], x['name']))

# Q1.5 -- hoisted from calculate_drishti_for_planets()'s own former
# local variable to a module-level constant, byte-for-byte identical
# values, so calculate_house_aspects() (below) can reuse the exact
# same drishti rule table instead of duplicating it. Pure refactor --
# calculate_drishti_for_planets()'s own behavior is unchanged.
DRISHTI_RULES = {
    "Saturn": [3, 7, 10],
    "Mars": [4, 7, 8],
    "Jupiter": [5, 7, 9],
    "Rahu": [5, 7, 9],
    "Ketu": [5, 7, 9]
}


def calculate_drishti_for_planets(planets):
    drishti_rules = DRISHTI_RULES

    house_planet_map = {i: [] for i in range(1, 13)}
    for p in planets:
        house_planet_map[p['house']].append(p['name'])

    aspect_data = {p['name']: {"aspecting": [], "aspected_by": []} for p in planets}

    for p in planets:
        rules = drishti_rules.get(p['name'], [7])
        for drishti_count in rules:
            target_house = (p['house'] + drishti_count - 1) % 12 or 12
            if house_planet_map.get(target_house):
                aspect_data[p['name']]["aspecting"].append(
                    f"{', '.join(house_planet_map[target_house])} ({drishti_count}th drishti)"
            )

    for p in planets:
        for other in planets:
            if other['name'] == p['name']:
                continue
            rules = drishti_rules.get(other['name'], [7])
            for drishti_count in rules:
                target_house = (other['house'] + drishti_count - 1) % 12 or 12
                if target_house == p['house']:
                    aspect_data[p['name']]["aspected_by"].append(
                        f"{other['name']} ({drishti_count}th drishti)"
                    )

    return aspect_data


def calculate_house_aspects(planets):
    """
    Q1.5 -- Paid Report Product Intelligence Data Foundation.

    House-indexed drishti (special aspect) facts: for each house 1-12,
    which planets' aspects (DRISHTI_RULES -- the SAME table
    calculate_drishti_for_planets() already uses for planet-to-planet
    aspects, reused verbatim here, never re-invented) reach it,
    regardless of whether that house is occupied. This is the one
    thing calculate_drishti_for_planets() cannot answer on its own --
    it only records an aspect where the TARGET house already has a
    planet in it, so an aspect onto an EMPTY house (e.g. an empty 7th
    house) is invisible there. Applying the exact same rules house-by-
    house instead of planet-by-planet closes that gap without adding
    any new astrological doctrine.
    """
    house_aspects = {h: [] for h in range(1, 13)}
    for p in planets:
        rules = DRISHTI_RULES.get(p['name'], [7])
        for drishti_count in rules:
            target_house = (p['house'] + drishti_count - 1) % 12 or 12
            house_aspects[target_house].append(p['name'])
    return house_aspects

def calculate_shadbala_for_planets(planets):
    shadbala_data = {}
    for p in planets:
        base = p['house'] * 10
        bonus = (SIGNS.index(p['sign']) % 6) * 5
        shadbala_data[p['name']] = base + bonus
    return shadbala_data

def get_moon_longitude_lahiri(dob, tob, lat, lon):
    # T3 -- same canonical birthplace-local -> UTC conversion as
    # calculate_planet_positions() above (the single shared resolver,
    # never a second independent timezone implementation). utc_dt is
    # timezone-aware (tzinfo=UTC); Julian Day is built from its own
    # UTC calendar fields, correctly handling UTC date rollover.
    utc_dt = resolve_birth_utc_datetime(dob, tob, lat, lon)
    jd_ut = sky.julian_day(utc_dt.year, utc_dt.month, utc_dt.day,
                       utc_dt.hour + utc_dt.minute / 60.0)
    # BC-1 -- same sidereal call as calculate_planet_positions(), so the
    # Moon used for Vimshottari dasha is exactly the Moon shown in the
    # planet table. The old tropical-minus-ayanamsa path differed by
    # ~49" (nutation), shifting every dasha date by ~3-4 days versus
    # standard Lahiri software.
    moon_long = sky.sidereal_longitude(jd_ut, sky.MOON)
    return moon_long

def calculate_antardashas(maha_lord, maha_start, maha_years):
    antardashas = []
    maha_index = DASHA_SEQUENCE.index(maha_lord)
    ant_start = maha_start
    for i in range(9):
        antar_lord = DASHA_SEQUENCE[(maha_index + i) % 9]
        antar_days = (maha_years * DASHA_YEARS[antar_lord] * 365.25) / 120
        antar_end = ant_start + timedelta(days=antar_days)
        antardashas.append({
            'planet': antar_lord,
            'start': ant_start.strftime('%Y-%m-%d'),
            'end': antar_end.strftime('%Y-%m-%d')
        })
        ant_start = antar_end
    return antardashas

def calculate_vimshottari_dasha(moon_deg, birth_date):
    nakshatra_size = 13 + 1/3
    nakshatra_index = int(moon_deg // nakshatra_size)
    dasha_lord = DASHA_SEQUENCE[nakshatra_index % 9]
    fraction_passed = (moon_deg % nakshatra_size) / nakshatra_size
    total_years = DASHA_YEARS[dasha_lord]
    elapsed_days = fraction_passed * total_years * 365.25
    start_date = birth_date - timedelta(days=elapsed_days)

    mahadashas = []
    current_index = DASHA_SEQUENCE.index(dasha_lord)
    md_start = start_date
    for i in range(9):
        lord = DASHA_SEQUENCE[(current_index + i) % 9]
        years = DASHA_YEARS[lord]
        md_end = md_start + timedelta(days=years * 365.25)
        antardashas = calculate_antardashas(lord, md_start, DASHA_YEARS[lord])
        mahadashas.append({
            'mahadasha': lord,
            'start': md_start.strftime('%Y-%m-%d'),
            'end': md_end.strftime('%Y-%m-%d'),
            'antardashas': antardashas
        })
        md_start = md_end
    return mahadashas

def get_current_dasha(mahadashas):
    today = datetime.now().date()
    current_maha = None
    for md in mahadashas:
        start = datetime.strptime(md["start"], "%Y-%m-%d").date()
        end = datetime.strptime(md["end"], "%Y-%m-%d").date()
        if start <= today <= end:
            current_maha = md
            break
    if not current_maha:
        current_maha = mahadashas[0]

    current_antar = None
    for ad in current_maha["antardashas"]:
        start = datetime.strptime(ad["start"], "%Y-%m-%d").date()
        end = datetime.strptime(ad["end"], "%Y-%m-%d").date()
        if start <= today <= end:
            current_antar = ad
            break
    if not current_antar:
        current_antar = current_maha["antardashas"][0]

    return current_maha, current_antar

# ----------------- MAIN KUNDALI FUNCTION -----------------
def calculate_full_kundali(name, dob, tob, lat, lon, user_id=None, language='en'):
    if user_id:
        # 🔮 personalized kundali
        print(f"User based kundali for {user_id}")
    else:
        # 🌐 normal kundali (website)
        print("Guest kundali")
    planets = calculate_planet_positions(dob, tob, lat, lon)

    drishti_info = calculate_drishti_for_planets(planets)
    shadbala_info = calculate_shadbala_for_planets(planets)

    for p in planets:
        p['aspecting'] = drishti_info[p['name']]['aspecting']
        p['aspected_by'] = drishti_info[p['name']]['aspected_by']
        p['shadbala'] = shadbala_info[p['name']]

    moon_deg = get_moon_longitude_lahiri(dob, tob, lat, lon)
    birth_date = datetime.strptime(f"{dob} {tob}", "%Y-%m-%d %H:%M")
    mahadashas = calculate_vimshottari_dasha(moon_deg, birth_date)
    current_maha, current_antar = get_current_dasha(mahadashas)

    # U4A.1 -- the save_dasha_to_db(user_id, mahadashas) call that used
    # to sit here was removed; see the note above this function's
    # imports. This calculation function no longer has any DB
    # dependency of its own -- it stays a pure function of its inputs.

    moon_sign = next((p['sign'] for p in planets if p["name"] == "Moon"), None)
    lagna_sign = next((p['sign'] for p in planets if "Ascendant" in p["name"]), None)
    # 🌙 Moon Sign Traits (with safe fallback)
    try:
        moon_traits = get_zodiac_traits(moon_sign, language)
    except Exception as e:
        print(f"⚠️ Moon traits error: {e}")
        moon_traits = {
            "sign": moon_sign,
            "summary": "Moon sign data unavailable.",
            "image": f"/zodiac/{moon_sign.lower()}.png",
        }

    grah_dasha = get_grah_dasha_block(
        lagna_sign, current_maha, current_antar, planets, language
    )

    planet_overview = get_planet_overview(planets, language)


    # ✅ Load Lagna Trait from JSON
    try:
        file_path = (
            "data/lagna_traits_hi.json"
            if language == "hi"
            else "data/lagna_traits_en.json"
        )
        with open(file_path, encoding="utf-8") as f:
            lagna_traits_data = json.load(f)
            lagna_trait_text = lagna_traits_data.get(lagna_sign, {}).get(language, "")
            # fallback if key structure is simple string
            if not lagna_trait_text and isinstance(lagna_traits_data.get(lagna_sign), str):
                lagna_trait_text = lagna_traits_data.get(lagna_sign)
    except Exception as e:
        print("⚠️ Lagna traits load error:", e)
        lagna_trait_text = "Lagna description not found."

      # ✅ Inject Manglik Dosh Analysis
    # The report language is the function's own argument (it was passed inside the dict and ignored,
    # so Hindi requests got English text).
    manglik_result = build_manglik_dosh({
        "planets": planets,
        "lagna_sign": lagna_sign,
        "moon_sign": moon_sign,
    }, language)

    kaalsarp_result = generate_kaalsarp_dosh_report(planets, language)

    # ✅ Inject Sadhesati Report
    sadhesati_result = generate_sadhesati_report({
        "planets": planets,
        "moon_sign": moon_sign,
        "language": language
    })
    # ✅ Inject Rajyoga
    budh_aditya_result = evaluate_budh_aditya_from_planets(planets, language)
    chandra_mangal_result = evaluate_chandra_mangal_from_planets(planets, language)
    adhi_rajyog_result = evaluate_adhi_rajyog_from_planets(planets, language)
    lagna_house = 1  # Ascendant is always treated as 1st house
    dhan_yog_result = evaluate_dhan_yog_from_planets(planets, language, lagna_sign)
    dharma_karmadhipati_result = evaluate_dharma_karmadhipati(planets, language, lagna_sign)
    gajakesari_result = evaluate_gajakesari(planets, language)
    kuber_rajyog_result = evaluate_kuber_rajyog_from_planets(planets, language)
    lakshmi_yog_result = evaluate_lakshmi_yog(planets, language, lagna_sign)
    neechbhang_rajyog_result = evaluate_neechbhang(planets, language)
    panch_mahapurush_result = evaluate_panch_mahapurush_yog(planets, language)
    parashari_rajyog_result = evaluate_parashari_rajyog(planets, language, lagna_sign)
    rajya_sambandh_result = evaluate_rajya_sambandh_rajyog(planets, language, lagna_sign)
    shubh_kartari_result = evaluate_shubh_kartari_yog(planets, language)
    vipreet_rajyog_result = evaluate_vipreet_rajyog(planets, lagna_sign, language)
    gemstone_suggestion = recommend_gemstone_from_lagna_9th(lagna_sign, planets,language)

    # Q1.5 -- Paid Report Product Intelligence Data Foundation. Smallest
    # safe additive wiring, mirroring exactly how gemstone_suggestion
    # (above) and sadhesati_result (below) are already computed and
    # attached: build_foreign_travel() is a complete, already-tested,
    # bilingual 9th/12th-house-lord + drishti analyzer that existed in
    # this codebase but was never called from here -- no astrology
    # logic is duplicated, only invoked, with the exact input shape
    # ({"planets": ..., "lagna_sign": ...}) it already expects (the
    # same pattern build_manglik_dosh() below already uses).
    foreign_travel_result = build_foreign_travel(
        {"planets": planets, "lagna_sign": lagna_sign}, lang=language
    )
    # Q1.5 -- house-indexed aspect facts (see calculate_house_aspects()
    # docstring above), computed once here alongside the existing
    # planet-indexed drishti_info this function already builds.
    house_aspects = calculate_house_aspects(planets)

    moon_sign = next((p['sign'] for p in planets if p["name"] == "Moon"), None)
    lagna_sign = next((p['sign'] for p in planets if "Ascendant" in p["name"]), None)

    print("🔁 Render rebuild test - zodiac path active")


    return {
        "name": name,
        "dob": dob,
        "tob": tob,
        "latitude": lat,
        "longitude": lon,
        "lagna_sign": lagna_sign,
        "rashi": moon_sign,
        "Planets": planets,
        "planets": planets,
        "Mahadasha": mahadashas,
        "current_mahadasha": current_maha,
        "current_antardasha": current_antar,
        "moon_traits": moon_traits,
        "lagna_trait": lagna_trait_text,  
        "grah_dasha_block": grah_dasha,
        "planet_overview" : planet_overview,
        "manglik_dosh": manglik_result,
        "kaalsarp_dosh": kaalsarp_result,
        "sadhesati": sadhesati_result,
        "budh_aditya_yog": budh_aditya_result,
        "chandra_mangal_yog": chandra_mangal_result,
        "adhi_rajyog": adhi_rajyog_result,
        "dhan_yog": dhan_yog_result,
        "dharma_karmadhipati_rajyog": dharma_karmadhipati_result,
        "gajakesari_yog": gajakesari_result,
        "kuber_rajyog": kuber_rajyog_result,
        "lakshmi_yog": lakshmi_yog_result,
        "neechbhang_rajyog": neechbhang_rajyog_result,  
        "panch_mahapurush_yog": panch_mahapurush_result,
        "parashari_rajyog": parashari_rajyog_result,
        "rajya_sambandh_rajyog": rajya_sambandh_result,
        "shubh_kartari_yog": shubh_kartari_result,
        "vipreet_rajyog": vipreet_rajyog_result,
        "gemstone_suggestion": gemstone_suggestion,
        # Q1.5 additions -- purely additive, no existing key touched.
        "foreign_travel": foreign_travel_result,
        "house_aspects": house_aspects,
    }


