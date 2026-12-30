import datetime
import pytz

import jyotish_sky as sky

# -----------------------------
# CONFIG
# -----------------------------

IST = pytz.timezone("Asia/Kolkata")

RASHIS = [
    "Aries","Taurus","Gemini","Cancer","Leo","Virgo",
    "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"
]

PLANETS = (sky.SUN, sky.MOON, sky.MARS, sky.MERCURY, sky.JUPITER, sky.VENUS, sky.SATURN, sky.RAHU)


# -----------------------------
# INTERNAL UTILS
# -----------------------------

def _to_julian_day(dt: datetime.datetime) -> float:
    """Convert datetime to Julian Day (UTC)"""
    dt_utc = dt.astimezone(pytz.UTC)
    hour = dt_utc.hour + dt_utc.minute/60 + dt_utc.second/3600
    return sky.julian_day(dt_utc.year, dt_utc.month, dt_utc.day, hour)


# -----------------------------
# CORE FUNCTIONS
# -----------------------------

def get_planet_longitude(planet: str, dt: datetime.datetime) -> float:
    """
    Returns sidereal longitude (0–360°)
    """
    jd = _to_julian_day(dt)
    if planet == "Ketu":
        return (get_planet_longitude("Rahu", dt) + 180) % 360
    return (sky.tropical_longitude(jd, planet) - sky.ayanamsa(jd)) % 360


def get_planet_rashi(planet: str, dt: datetime.datetime) -> str:
    """
    Returns rashi name
    """
    lon = get_planet_longitude(planet, dt)
    return RASHIS[int(lon // 30)]


def get_planet_degree(planet: str, dt: datetime.datetime) -> float:
    """
    Degree within rashi (0–30)
    """
    lon = get_planet_longitude(planet, dt)
    return round(lon % 30, 2)


def get_current_datetime_ist() -> datetime.datetime:
    """
    Current IST datetime
    """
    return datetime.datetime.now(IST)

if __name__ == "__main__":
    now = get_current_datetime_ist()

    print("Jupiter:", get_planet_rashi("Jupiter", now))
    print("Saturn:", get_planet_rashi("Saturn", now))