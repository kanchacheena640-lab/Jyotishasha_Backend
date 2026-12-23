"""Divisional charts (vargas) from full-precision sidereal longitude, Parashari rules.

Integer micro-arcseconds are used so a planet on a division edge never moves
sign because of float rounding. D60 is left out on purpose: its lagna changes
every ~2 minutes, so an ordinary birth time cannot support it.
"""
from __future__ import annotations

from modules.payments.spouse_evidence import (
    CIRCLE_UAS, SIGN_ORDER, dignity, house_of_sign, navamsa_sign_from_longitude, to_uas,
)

SIGN_UAS = CIRCLE_UAS // 12

VARGA_LABELS = {
    "D1": "Rashi / Lagna chart",
    "D2": "Hora (wealth)",
    "D4": "Chaturthamsa (property, home)",
    "D7": "Saptamsa (children)",
    "D9": "Navamsa (marriage, inner strength of planets)",
    "D10": "Dashamsa (career)",
    "D12": "Dwadashamsa (parents)",
    "D24": "Chaturvimshamsa (education)",
    "D30": "Trimshamsa (difficulties, health)",
}

# D30: (degrees, sign) slices inside an odd / even sign.
_D30_ODD = ((5, "Aries"), (5, "Aquarius"), (8, "Sagittarius"), (7, "Gemini"), (5, "Libra"))
_D30_EVEN = ((5, "Taurus"), (7, "Virgo"), (8, "Pisces"), (5, "Capricorn"), (5, "Scorpio"))


def varga_sign(longitude: float, varga: str) -> str:
    uas = to_uas(longitude)
    sign, within = divmod(uas, SIGN_UAS)
    odd = sign % 2 == 0  # Aries is the 1st (odd) sign

    def part(n: int) -> int:
        return within * n // SIGN_UAS

    if varga == "D1":
        idx = sign
    elif varga == "D2":
        first_half = part(2) == 0
        return "Leo" if first_half == odd else "Cancer"
    elif varga == "D4":
        idx = sign + 3 * part(4)
    elif varga == "D7":
        idx = sign + (0 if odd else 6) + part(7)
    elif varga == "D9":
        return navamsa_sign_from_longitude(longitude)
    elif varga == "D10":
        idx = sign + (0 if odd else 8) + part(10)
    elif varga == "D12":
        idx = sign + part(12)
    elif varga == "D24":
        idx = (4 if odd else 3) + part(24)
    elif varga == "D30":
        edge = 0
        for degrees, name in (_D30_ODD if odd else _D30_EVEN):
            edge += degrees * SIGN_UAS // 30
            if within < edge:
                return name
        raise AssertionError("unreachable")
    else:
        raise ValueError(f"Unsupported varga {varga!r}")
    return SIGN_ORDER[idx % 12]


def build_varga(planets: list, varga: str) -> dict:
    """{"varga", "label", "lagna", "planets": [{name, sign, house, dignity}]}."""
    asc = next(p for p in planets if "Ascendant" in p["name"])
    lagna = varga_sign(asc["longitude"], varga)
    rows = []
    for p in planets:
        if "Ascendant" in p["name"]:
            continue
        sign = varga_sign(p["longitude"], varga)
        rows.append({
            "name": p["name"], "sign": sign, "house": house_of_sign(lagna, sign),
            "dignity": dignity(p["name"], sign), "retrograde": p.get("retrograde"),
        })
    return {"varga": varga, "label": VARGA_LABELS[varga], "lagna": lagna, "planets": rows}
