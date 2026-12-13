"""Lal Kitab Kundli report (Rs199): deterministic chart facts.

Lal Kitab fixes Aries as house 1, so a planet's house = its sidereal sign number.
Rules mirror the website tool (jyotishasha-frontend lib/lalKitab.ts); keep both in step.
LOCKED (13-12-2026): rules and upay approved by Shiksha Sharma; test_lal_kitab_report.py pins them.
"""
from __future__ import annotations

PRODUCT_SLUG = "lal_kitab_report"

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio",
         "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
PLANETS_HI = {"Sun": "सूर्य", "Moon": "चंद्र", "Mars": "मंगल", "Mercury": "बुध", "Jupiter": "गुरु",
              "Venus": "शुक्र", "Saturn": "शनि", "Rahu": "राहु", "Ketu": "केतु"}

PAKKA_GHAR = {"Sun": 1, "Moon": 4, "Mars": 3, "Mercury": 7, "Jupiter": 2, "Venus": 7, "Saturn": 8, "Rahu": 12, "Ketu": 6}
LK_DIGNITY = {
    "Sun": ([1], [7]), "Moon": ([2], [8]), "Mars": ([10], [4]), "Mercury": ([6], [12]),
    "Jupiter": ([4], [10]), "Venus": ([12], [6]), "Saturn": ([7], [1]),
    "Rahu": ([3, 6], [8, 9, 12]), "Ketu": ([9, 12], [6, 8]),
}

PLANET_UPAY = {
    "Sun": ("Flow a little jaggery (gud) in running water on Sundays.", "रविवार को बहते पानी में थोड़ा गुड़ प्रवाहित करें।"),
    "Moon": ("Keep a piece of silver with you and take your mother's blessings daily.", "चांदी का टुकड़ा पास रखें और रोज़ माता का आशीर्वाद लें।"),
    "Mars": ("Flow sweet batashe or revdi in running water on Tuesdays.", "मंगलवार को बहते पानी में बताशे या रेवड़ी प्रवाहित करें।"),
    "Mercury": ("Feed green fodder to a cow on Wednesdays.", "बुधवार को गाय को हरा चारा खिलाएं।"),
    "Jupiter": ("Apply a saffron (kesar) tilak and respect elders and teachers.", "केसर का तिलक लगाएं और बड़ों व गुरु का सम्मान करें।"),
    "Venus": ("Feed green fodder or jowar to a white cow and keep your clothes and body clean.", "सफ़ेद गाय को हरा चारा या ज्वार खिलाएं और कपड़े व शरीर साफ़ रखें।"),
    "Saturn": ("Donate mustard oil on Saturdays and avoid alcohol.", "शनिवार को सरसों का तेल दान करें और शराब से दूर रहें।"),
    "Rahu": ("Flow a coconut in running water, and wash barley (jau) in milk and flow it in running water.", "बहते पानी में नारियल प्रवाहित करें, और जौ को दूध से धोकर बहते पानी में बहाएं।"),
    "Ketu": ("Feed a dog and donate a black-and-white blanket.", "कुत्ते को रोटी खिलाएं और काला-सफ़ेद कंबल दान करें।"),
}

# key, (en name, hi name), planets, houses, (en upay, hi upay)
RIN_RULES = [
    ("pitru", ("Pitru Rin (ancestral debt)", "पितृ ऋण"), ["Venus", "Mercury", "Rahu"], [2, 5, 9, 12],
     ("Collect an equal share of money from every blood relative and, on one day, donate it at a temple or religious place (or use it in its construction).",
      "सभी रक्त संबंधियों से बराबर हिस्सा पैसा लेकर एक ही दिन मंदिर/धर्मस्थान में दान करें (या उसके निर्माण में लगाएं)।")),
    ("swayam", ("Swayam Rin (self debt)", "स्वयं ऋण"), ["Venus", "Saturn", "Rahu", "Ketu"], [5],
     ("Collect an equal share of money from every blood relative and do a yagya/havan with it on one day.",
      "सभी रक्त संबंधियों से बराबर हिस्सा पैसा लेकर एक ही दिन यज्ञ/हवन कराएं।")),
    ("matru", ("Matru Rin (debt to mother)", "मातृ ऋण"), ["Ketu"], [4],
     ("Collect an equal amount of silver from every blood relative and flow it in a river on one day.",
      "सभी रक्त संबंधियों से बराबर मात्रा में चांदी लेकर एक ही दिन बहते पानी/नदी में प्रवाहित करें।")),
    ("stri", ("Stri Rin (debt to wife/women)", "स्त्री ऋण"), ["Sun", "Moon", "Rahu"], [2, 7],
     ("Collect an equal share of money from every blood relative and feed 100 cows on one day.",
      "सभी रक्त संबंधियों से बराबर हिस्सा पैसा लेकर एक ही दिन 100 गायों को चारा/भोजन खिलाएं।")),
    ("sambandhi", ("Sambandhi Rin (debt to relatives)", "संबंधी ऋण"), ["Mercury", "Ketu"], [1, 8],
     ("Collect an equal share of money from every blood relative and, on one day, give it at a temple or pilgrimage place for langar (food).",
      "सभी रक्त संबंधियों से बराबर हिस्सा पैसा लेकर एक ही दिन मंदिर/तीर्थ स्थान पर लंगर (भोजन) के लिए दें।")),
    ("behen", ("Behen/Beti Rin (debt to sister/daughter)", "बहन/बेटी ऋण"), ["Moon"], [3, 6],
     ("Collect an equal number of yellow cowries from every blood relative, burn them and flow the ash in running water on the same day.",
      "सभी रक्त संबंधियों से बराबर पीली कौड़ियां लेकर जलाएं और राख उसी दिन बहते पानी में बहाएं।")),
    ("zulm", ("Zulm Rin (debt of cruelty)", "ज़ुल्म ऋण"), ["Sun", "Moon", "Mars"], [10, 11],
     ("Collect an equal share of money from every blood relative and feed 100 labourers or poor people on one day.",
      "सभी रक्त संबंधियों से बराबर हिस्सा पैसा लेकर एक ही दिन 100 मज़दूरों/गरीबों को भोजन कराएं।")),
    ("ajanma", ("Ajanma Rin (debt of the unborn)", "अजन्मा ऋण"), ["Sun", "Venus", "Mars"], [12],
     ("Collect one coconut from every blood relative and flow them in running water on one day.",
      "हर रक्त संबंधी से एक-एक नारियल लेकर एक ही दिन बहते पानी में प्रवाहित करें।")),
    ("daivik", ("Daivik Rin (divine debt)", "दैविक ऋण"), ["Moon", "Mars"], [6],
     ("Collect an equal share of money from every blood relative and feed 100 dogs on one day.",
      "सभी रक्त संबंधियों से बराबर हिस्सा पैसा लेकर एक ही दिन 100 कुत्तों को भोजन कराएं।")),
]


class LalKitabEvidenceError(ValueError):
    pass


def lk_house(p: dict) -> int | None:
    lon = p.get("longitude")
    if isinstance(lon, (int, float)):
        return int((float(lon) % 360) // 30) + 1
    sign = p.get("sign")
    return SIGNS.index(sign) + 1 if sign in SIGNS else None


def build_lal_kitab_evidence(kundali: dict) -> dict:
    planets = {p.get("name"): p for p in (kundali.get("Planets") or kundali.get("planets") or [])}
    placements = []
    for name in PLANETS:
        p = planets.get(name)
        house = lk_house(p) if p else None
        if not house:
            raise LalKitabEvidenceError(f"{name} placement missing")
        uchch, neech = LK_DIGNITY[name]
        placements.append({
            "planet": name, "house": house, "retrograde": bool(p.get("retrograde")),
            "pakka_ghar": PAKKA_GHAR[name], "pakka": PAKKA_GHAR[name] == house,
            "dignity": "uchch" if house in uchch else "neech" if house in neech else None,
        })
    rin = []
    for key, name, rp, rh, upay in RIN_RULES:
        by = [p for p in placements if p["planet"] in rp and p["house"] in rh]
        if by:
            rin.append({"key": key, "en": name[0], "hi": name[1], "upay_en": upay[0], "upay_hi": upay[1],
                        "by": [{"planet": b["planet"], "house": b["house"]} for b in by]})
    by_house = {h: [p["planet"] for p in placements if p["house"] == h] for h in range(1, 13)}
    return {
        "placements": placements,
        "rin": rin,
        "weak": [p["planet"] for p in placements if p["dignity"] == "neech"],
        "empty_houses": [h for h, v in by_house.items() if not v],
        "by_house": by_house,
    }
