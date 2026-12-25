"""The consultation (one person or a Kundali Milan) as a PDF for the client: charts, first reading, questions and
answers, dasha dates.

Built in memory from what the page sends plus freshly calculated charts; nothing is saved.
"""
from __future__ import annotations

import os

from weasyprint import HTML

from modules.consult_desk.brand import brand
from modules.consult_desk.facts import build_facts, dmy
from modules.consult_desk.milan import build_milan
from modules.consult_desk.prompt import MILAN_READING_KEYS
from modules.payments.baby_kundali_evidence import NAKSHATRAS, NAKSHATRAS_HI, PLANETS_HI, SIGNS_HI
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
    "hi": {"title": "ज्योतिष परामर्श", "name": "नाम", "dob": "जन्म तिथि", "tob": "जन्म समय",
           "approx": "अनुमानित", "pob": "जन्म स्थान", "lagna": "लग्न", "rashi": "राशि", "date": "परामर्श तिथि",
           "now": "अभी की दशा", "charts": "कुंडली", "recent": "पिछले कुछ महीनों की स्थिति", "qa": "आपके प्रश्न",
           "why": "ग्रह स्थिति", "rule": "वैदिक नियम", "maha": "महादशा", "praty": "प्रत्यंतर दशा",
           "dasha": "महादशा और अंतर्दशा", "running": "अभी चल रही है", "page": "पृष्ठ"},
    "hinglish": {"title": "Jyotish Paramarsh", "name": "Naam", "dob": "Janm tithi",
                 "tob": "Janm samay", "approx": "andaaza", "pob": "Janm sthan", "lagna": "Lagna", "rashi": "Rashi",
                 "date": "Paramarsh tithi", "now": "Abhi ki dasha", "charts": "Kundali",
                 "recent": "Pichhle kuch mahino ki sthiti", "qa": "Aapke sawal", "why": "Grah sthiti", "rule": "Vedic niyam",
                 "maha": "Mahadasha", "praty": "Pratyantar dasha",
                 "dasha": "Mahadasha aur antardasha", "running": "Abhi chal rahi hai",
                 "page": "Page"},
    "en": {"title": "Astrology consultation", "name": "Name", "dob": "Birth date",
           "tob": "Birth time", "approx": "approximate", "pob": "Birth place", "lagna": "Lagna", "rashi": "Moon sign",
           "date": "Consultation date", "now": "Running dasha", "charts": "Charts", "recent": "The last few months",
           "qa": "Your questions", "why": "Planetary condition", "rule": "Vedic rule", "maha": "Mahadasha",
           "praty": "Pratyantar dasha", "dasha": "Mahadasha and antardasha",
           "running": "Running now", "page": "Page"},
}
MILAN_TEXT = {
    "hi": {"title": "कुंडली मिलान", "boy": "वर", "girl": "कन्या", "nakshatra": "नक्षत्र", "guna": "गुण मिलान", "koota": "कूट",
           "score": "अंक", "result": "परिणाम", "total": "कुल", "mangal": "मंगल दोष", "charts": "दोनों की कुंडली",
           "reading": "दोनों कुंडलियों का मेल", "harmony": "जहाँ मेल अच्छा है", "friction": "जहाँ ध्यान रखना है",
           "coming_time": "आने वाला समय", "guide": "गुण मिलान पूरे मिलान का एक भाग है। निर्णय दोनों कुंडलियों को साथ देखकर लिया जाता है।",
           "cancelled_note": "जिस दोष का परिहार है, उसके अंक कुल में जोड़े गए हैं ({0} अंक)।"},
    "hinglish": {"title": "Kundali Milan", "boy": "Var", "girl": "Kanya", "nakshatra": "Nakshatra", "guna": "Gun milan",
                 "koota": "Koot", "score": "Ank", "result": "Parinaam", "total": "Kul", "mangal": "Mangal dosh",
                 "charts": "Dono ki kundali", "reading": "Dono kundaliyon ka mel", "harmony": "Jahan mel achchha hai",
                 "friction": "Jahan dhyan rakhna hai", "coming_time": "Aane wala samay",
                 "guide": "Gun milan poore milan ka ek hissa hai. Nirnay dono kundaliyan saath dekhkar liya jata hai.",
                 "cancelled_note": "Jis dosh ka parihar hai, uske ank kul me jode gaye hain ({0} ank)."},
    "en": {"title": "Kundali Milan", "boy": "Groom", "girl": "Bride", "nakshatra": "Nakshatra", "guna": "Guna Milan",
           "koota": "Koota", "score": "Points", "result": "Result", "total": "Total", "mangal": "Mangal dosh",
           "charts": "Both charts", "reading": "How the two charts go together", "harmony": "Where you suit each other",
           "friction": "What needs care", "coming_time": "The time ahead",
           "guide": "Guna Milan is one part of the matching. The judgement comes from both charts read together.",
           "cancelled_note": "Points of a cancelled dosh are counted in the total ({0} points)."},
}
KOOTAS = {"varna": ("वर्ण", "Varna"), "vashya": ("वश्य", "Vashya"), "tara": ("तारा", "Tara"), "yoni": ("योनि", "Yoni"),
          "graha_maitri": ("ग्रह मैत्री", "Graha Maitri"), "gana": ("गण", "Gana"), "bhakoot": ("भकूट", "Bhakoot"),
          "nadi": ("नाड़ी", "Nadi")}
# Koota values in Hindi; signs and planets come from their own tables. English and Hinglish keep the engine's words.
VALUES_HI = {
    "Brahmin": "ब्राह्मण", "Kshatriya": "क्षत्रिय", "Vaishya": "वैश्य", "Shudra": "शूद्र",
    "Chatushpada": "चतुष्पद", "Nara": "मानव", "Jalchar": "जलचर", "Vanacara": "वनचर", "Keeta": "कीट",
    "Janma": "जन्म", "Sampat": "संपत", "Vipat": "विपत", "Kshema": "क्षेम", "Pratyak": "प्रत्यक", "Sadhaka": "साधक",
    "Naidhana": "नैधन", "Mitra": "मित्र", "Ati Mitra": "अति मित्र",
    "Ashwa": "अश्व", "Gaja": "गज", "Mesha": "मेष", "Sarpa": "सर्प", "Shwan": "श्वान", "Marjar": "मार्जार", "Mushak": "मूषक",
    "Go": "गौ", "Mahish": "महिष", "Vyaghra": "व्याघ्र", "Mriga": "मृग", "Vanar": "वानर", "Nakul": "नकुल", "Simha": "सिंह",
    "Deva": "देव", "Manushya": "मनुष्य", "Rakshasa": "राक्षस", "Aadi": "आदि", "Madhya": "मध्य", "Antya": "अंत्य",
}
STATUS = {
    "hi": {"pass": "उत्तम", "partial": "सामान्य", "fail": "कमज़ोर", "dosha": "दोष", "cancelled": "दोष का परिहार"},
    "hinglish": {"pass": "Uttam", "partial": "Samanya", "fail": "Kamzor", "dosha": "Dosh", "cancelled": "Dosh ka parihar"},
    "en": {"pass": "Good", "partial": "Average", "fail": "Weak", "dosha": "Dosh", "cancelled": "Dosh cancelled"},
}
MANGAL = {
    "hi": {"Strong": "है", "Partial": "आंशिक है", "Cancelled": "परिहार है", "None": "नहीं है",
           "none": "दोनों में प्रभावी मंगल दोष नहीं है।", "both": "दोनों में मंगल दोष है, इसलिए संतुलन बनता है।",
           "one_sided": "प्रभावी मंगल दोष एक ही कुंडली में है, इसलिए इसे ध्यान से देखा जाता है।"},
    "hinglish": {"Strong": "Hai", "Partial": "Aanshik hai", "Cancelled": "Parihar hai", "None": "Nahi hai",
                 "none": "Dono me prabhavi Mangal dosh nahi hai.", "both": "Dono me Mangal dosh hai, isliye santulan banta hai.",
                 "one_sided": "Prabhavi Mangal dosh ek hi kundali me hai, isliye ise dhyan se dekha jata hai."},
    "en": {"Strong": "Present", "Partial": "Partly present", "Cancelled": "Cancelled", "None": "Not present",
           "none": "Neither chart has an effective Mangal dosh.", "both": "Both charts have Mangal dosh, so it balances.",
           "one_sided": "Only one chart has an effective Mangal dosh, so it is looked at with care."},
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


def _words(language: str) -> tuple:
    """(planet name, sign name) functions for this language."""
    planets = {"hi": PLANETS_HI, "hinglish": PLANETS_ROMAN}.get(language) or {p: p for p in PLANETS_ROMAN}
    sign = (lambda s: SIGNS_HI[SIGNS.index(s)]) if language == "hi" else (lambda s: s)
    return planets.__getitem__, sign


def _render(template: str, language: str, **values) -> bytes:
    planet, sign = _words(language)
    html = env.get_template(template).render(
        lang="hi" if language == "hi" else "en", fonts=os.path.join(BASE_DIR, "fonts"), dmy=dmy, planet=planet, sign=sign,
        b=brand(language), **values)
    return HTML(string=html).write_pdf()


def build_pdf(birth: dict, language: str, name: str, place: str, approx: bool, reading: str, turns: list) -> bytes:
    """turns: [{question, say_to_client, planetary_reason, vedic_rule, topic}]. Raises BirthTimezoneError on bad birth data."""
    topics = [t["topic"] for t in turns] or ["general"]
    facts = build_facts(birth, topics[0], more_topics=tuple(topics[1:]))
    return _render(
        "consult_desk.html", language, t=TEXT[language], name=name, place=place, dob=dmy(birth["dob"]), tob=birth["tob"],
        approx=approx, today=dmy(facts["today"]), lagna=facts["lagna"]["sign"], rashi=facts["moon_sign"],
        charts=[_chart(v, language) for v in facts["vargas"]], reading=reading, turns=turns,
        tree=facts["dasha"]["tree"],
        now_maha=next((m for m in facts["dasha"]["tree"] if m["state"] == "current"), None),
        current=facts["dasha"]["current"],
    )


def _koota_rows(match: dict, language: str) -> list:
    planet, sign = _words(language)
    hindi = language == "hi"

    def value(key: str, v: str) -> str:
        if key == "graha_maitri":
            return planet(v)
        if key == "bhakoot":
            return sign(v)
        return VALUES_HI[v] if hindi else v

    return [{"name": KOOTAS[k["key"]][0 if hindi else 1], "boy": value(k["key"], k["boy"]), "girl": value(k["key"], k["girl"]),
             "score": f"{k['score']:g}", "max": k["max"], "status": k["status"], "result": STATUS[language][k["status"]]}
            for k in match["kootas"]]


def build_milan_pdf(people: dict, language: str, reading: dict, turns: list) -> bytes:
    """people: {"boy"|"girl": {birth, name, place, approx}}; reading: the three parts, or empty."""
    topics = [t["topic"] for t in turns] or ["marriage"]
    facts = build_milan(people["boy"]["birth"], people["girl"]["birth"], topics[0], more_topics=tuple(topics[1:]))
    match, mt = facts["match"], MILAN_TEXT[language]
    couple = []
    for side in ("boy", "girl"):
        f, p = facts[side], people[side]
        nakshatra = f["moon"]["nakshatra"]
        couple.append({
            "label": mt[side], "name": p["name"], "place": p["place"], "approx": p["approx"], "dob": dmy(p["birth"]["dob"]),
            "tob": p["birth"]["tob"], "lagna": f["lagna"]["sign"], "rashi": f["moon_sign"],
            "nakshatra": NAKSHATRAS_HI[NAKSHATRAS.index(nakshatra)] if language == "hi" else nakshatra,
            "pada": f["moon"]["pada"], "charts": [_chart(v, language) for v in f["vargas"]], "current": f["dasha"]["current"],
            "tree": f["dasha"]["tree"], "mangal": MANGAL[language][f["mangal"]["strength"]],
        })
    return _render(
        "consult_desk_milan.html", language, t=TEXT[language], mt=mt, couple=couple, today=dmy(facts["today"]),
        kootas=_koota_rows(match, language), total=f"{match['total']:g}", max=match["max"],
        cancelled_note=mt["cancelled_note"].format(f"{match['cancelled_points']:g}") if match["cancelled_points"] else "",
        mangal_result=MANGAL[language][match["mangal"]["result"]],
        parts=[(mt[k], reading[k]) for k in MILAN_READING_KEYS if reading.get(k)], turns=turns,
    )
