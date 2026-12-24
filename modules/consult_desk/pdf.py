"""The consultation as a PDF for the client: charts, first reading, questions and answers, dasha dates.

Built in memory from what the page sends plus freshly calculated charts; nothing is saved.
"""
from __future__ import annotations

import os

from weasyprint import HTML

from modules.consult_desk.facts import build_facts, dmy
from modules.payments.baby_kundali_evidence import PLANETS_HI, SIGNS_HI
from pdf_generator_weasy import BASE_DIR, env
from summary_blocks import SIGN_LORDS

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn",
         "Aquarius", "Pisces"]
assert set(SIGNS) == set(SIGN_LORDS)
PLANETS_ROMAN = {"Sun": "Surya", "Moon": "Chandra", "Mars": "Mangal", "Mercury": "Budh", "Jupiter": "Guru",
                 "Venus": "Shukra", "Saturn": "Shani", "Rahu": "Rahu", "Ketu": "Ketu"}
ABBR_HI = {"Sun": "सू", "Moon": "चं", "Mars": "मं", "Mercury": "बु", "Jupiter": "गु", "Venus": "शु", "Saturn": "श",
           "Rahu": "रा", "Ketu": "के"}
VARGA_HI = {"D1": "लग्न कुंडली", "D2": "होरा (धन)", "D4": "चतुर्थांश (घर)", "D7": "सप्तांश (संतान)", "D9": "नवमांश",
            "D10": "दशमांश (करियर)", "D12": "द्वादशांश (माता-पिता)", "D24": "चतुर्विंशांश (पढ़ाई)", "D30": "त्रिंशांश (कष्ट)"}
VARGA_EN = {"D1": "Birth chart (D1)", "D2": "Hora (D2)", "D4": "Chaturthamsha (D4)", "D7": "Saptamsha (D7)",
            "D9": "Navamsha (D9)", "D10": "Dashamsha (D10)", "D12": "Dwadashamsha (D12)",
            "D24": "Chaturvimshamsha (D24)", "D30": "Trimshamsha (D30)"}
TEXT = {
    "hi": {"brand": "ज्योतिष आशा", "title": "ज्योतिष परामर्श", "name": "नाम", "dob": "जन्म तिथि", "tob": "जन्म समय",
           "approx": "अनुमानित", "pob": "जन्म स्थान", "lagna": "लग्न", "rashi": "राशि", "date": "परामर्श तिथि",
           "now": "अभी की दशा", "charts": "कुंडली", "recent": "पिछले कुछ महीनों की स्थिति", "qa": "आपके प्रश्न",
           "why": "ग्रह स्थिति", "rule": "वैदिक नियम", "maha": "महादशा", "praty": "प्रत्यंतर दशा",
           "dasha": "महादशा और अंतर्दशा", "running": "अभी चल रही है", "page": "पृष्ठ"},
    "hinglish": {"brand": "Jyotishasha", "title": "Jyotish Paramarsh", "name": "Naam", "dob": "Janm tithi",
                 "tob": "Janm samay", "approx": "andaaza", "pob": "Janm sthan", "lagna": "Lagna", "rashi": "Rashi",
                 "date": "Paramarsh tithi", "now": "Abhi ki dasha", "charts": "Kundali",
                 "recent": "Pichhle kuch mahino ki sthiti", "qa": "Aapke sawal", "why": "Grah sthiti", "rule": "Vedic niyam",
                 "maha": "Mahadasha", "praty": "Pratyantar dasha",
                 "dasha": "Mahadasha aur antardasha", "running": "Abhi chal rahi hai",
                 "page": "Page"},
    "en": {"brand": "Jyotishasha", "title": "Astrology consultation", "name": "Name", "dob": "Birth date",
           "tob": "Birth time", "approx": "approximate", "pob": "Birth place", "lagna": "Lagna", "rashi": "Moon sign",
           "date": "Consultation date", "now": "Running dasha", "charts": "Charts", "recent": "The last few months",
           "qa": "Your questions", "why": "Planetary condition", "rule": "Vedic rule", "maha": "Mahadasha",
           "praty": "Pratyantar dasha", "dasha": "Mahadasha and antardasha",
           "running": "Running now", "page": "Page"},
}
# Middle of each house in a 400 x 400 North Indian chart, house 1 at the top.
HOUSES = {1: (200, 100), 2: (100, 45), 3: (45, 100), 4: (100, 200), 5: (45, 300), 6: (100, 355), 7: (200, 300),
          8: (300, 355), 9: (355, 300), 10: (300, 200), 11: (355, 100), 12: (300, 45)}


def _chart(varga: dict, language: str) -> dict:
    """House texts with their positions in percent; the template draws the lines."""
    lagna = SIGNS.index(varga["lagna"])
    cells = []
    for h, (x, y) in HOUSES.items():
        names = [ABBR_HI[p["name"]] if language == "hi" else p["name"][:2]
                 for p in varga["planets"] if p["house"] == h]
        wide = 3 if h in (1, 4, 7, 10) else 2
        cells.append({"left": x / 4, "top": y / 4, "sign": (lagna + h - 1) % 12 + 1,
                      "rows": [" ".join(names[i:i + wide]) for i in range(0, len(names), wide)]})
    name = VARGA_HI if language == "hi" else VARGA_EN
    return {"title": name[varga["varga"]], "cells": cells}


def build_pdf(birth: dict, language: str, name: str, place: str, approx: bool, reading: str, turns: list) -> bytes:
    """turns: [{question, say_to_client, planetary_reason, vedic_rule, topic}]. Raises BirthTimezoneError on bad birth data."""
    topics = [t["topic"] for t in turns] or ["general"]
    facts = build_facts(birth, topics[0], more_topics=tuple(topics[1:]))
    planets = {"hi": PLANETS_HI, "hinglish": PLANETS_ROMAN}.get(language) or {p: p for p in PLANETS_ROMAN}
    sign = (lambda s: SIGNS_HI[SIGNS.index(s)]) if language == "hi" else (lambda s: s)
    html = env.get_template("consult_desk.html").render(
        t=TEXT[language], lang="hi" if language == "hi" else "en", fonts=os.path.join(BASE_DIR, "fonts"), dmy=dmy,
        planet=planets.__getitem__, name=name, place=place, dob=dmy(birth["dob"]), tob=birth["tob"], approx=approx,
        today=dmy(facts["today"]), lagna=sign(facts["lagna"]["sign"]), rashi=sign(facts["moon_sign"]),
        charts=[_chart(v, language) for v in facts["vargas"]], reading=reading, turns=turns,
        tree=facts["dasha"]["tree"],
        now_maha=next((m for m in facts["dasha"]["tree"] if m["state"] == "current"), None),
        current=facts["dasha"]["current"],
    )
    return HTML(string=html).write_pdf()
