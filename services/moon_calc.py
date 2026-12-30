# ============================================================
# File: services/moon_calc.py
# Purpose: Moonrise and Moonset calculation service
# Used in: Panchang API, Vrat logic, Event alerts
# ============================================================

from datetime import datetime, timedelta

import jyotish_sky as sky


def _convert_jd_to_local_datetime(jd, tz_offset):
    """Convert Julian Day to localized datetime."""
    utc_dt = datetime(2000, 1, 1, 12) + timedelta(days=jd - 2451545.0)
    return utc_dt.replace(microsecond=0) + timedelta(hours=tz_offset)


def get_moon_rise_set(date_obj, lat, lon, tz_offset=5.5):
    """
    Production-ready Moonrise + Moonset calculator.

    Args:
        date_obj (datetime.date or datetime)
        lat (float)
        lon (float)
        tz_offset (float) default IST = 5.5

    Returns:
        dict:
        {
            "moonrise": "05:57 AM" or None,
            "moonset": "05:48 PM" or None
        }
    """

    try:
        jd_ut = sky.julian_day(date_obj.year, date_obj.month, date_obj.day, 0.0) - (tz_offset / 24.0)

        rise, set_ = sky.next_moonrise_and_moonset(jd_ut, lat, lon)
        result = {
            name: _convert_jd_to_local_datetime(jd, tz_offset).strftime("%I:%M %p") if jd else None
            for name, jd in (("moonrise", rise), ("moonset", set_))
        }

        return result

    except Exception:
        return {
            "moonrise": None,
            "moonset": None
        }
