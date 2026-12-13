"""Lal Kitab Kundli report (Rs199): prompt, validation and PDF assembly.

One AI call writes the reading under fixed headings; every chart fact comes from
lal_kitab_evidence. Tables (placements, rin, upay) are built here from the evidence
only, so houses, rin and remedies in them can never be invented by the model.
"""
from __future__ import annotations

import re

from modules.payments.report_structured_output import ReportMetadataError
from modules.payments.lal_kitab_evidence import PLANETS_HI, PLANET_UPAY

SECTIONS = {
    "en": [
        "Your Lal Kitab Chart at a Glance",
        "Planet by Planet: What Each House Placement Means",
        "Strong Planets and Pakka Ghar",
        "Weak Planets and Their Upay",
        "Rin (Karmic Debts) in Your Chart",
        "Money, Career and Business",
        "Marriage, Family and Children",
        "Health and Daily Habits",
        "Lal Kitab Do's and Don'ts for You",
        "Your 43-Day Upay Plan",
    ],
    "hi": [
        "एक नज़र में आपकी लाल किताब कुंडली",
        "ग्रह-दर-ग्रह: हर घर का असर",
        "मज़बूत ग्रह और पक्का घर",
        "कमज़ोर ग्रह और उनके उपाय",
        "आपकी कुंडली के ऋण",
        "धन, करियर और व्यापार",
        "विवाह, परिवार और संतान",
        "स्वास्थ्य और दिनचर्या",
        "आपके लिए लाल किताब के क्या करें, क्या न करें",
        "आपका 43 दिन का उपाय प्लान",
    ],
}
MIN_WORDS = {"en": 1500, "hi": 1500}
_BANNED = re.compile(
    r"\bguarantee|100\s*%|will definitely|\bAI\b|ChatGPT|OpenAI|\bdeath\b|\bdie\b|short life|black magic|"
    r"गारंटी|निश्चित रूप से होगा|मृत्यु|अल्पायु|काला जादू|gemstone|ratna|रत्न",
    re.I,
)

UI = {
    "en": {
        "subtitle": "Lal Kitab chart (Aries as house 1), pakka ghar, 9 rin and personal upay",
        "rin_card": "Rin in your chart", "weak_card": "Weak (neech) planets", "strong_card": "Strong (uchch / pakka ghar)",
        "none": "None",
        "pl_h": "Your planets in the Lal Kitab chart", "pl_head": ["Planet", "House", "Pakka ghar", "Status"],
        "uchch": "Uchch (strong)", "neech": "Neech (weak)", "in_pakka": "In pakka ghar", "r": " (R)",
        "rin_h": "Rin (karmic debts) and family upay", "rin_head": ["Rin", "Formed by", "Upay"],
        "house": "house",
        "up_h": "Upay for weak planets", "up_head": ["Planet", "Upay"],
        "rule_h": "How to do Lal Kitab upay",
        "rule": "Do one upay for 40 or 43 days without a break, in daylight. Do not do two upay on the same day. If a day is missed, start again from day 1. Family upay for a rin are done together, on one day.",
        "no_rin": "No Lal Kitab rin is formed in your chart.",
        "disclaimer": ("This report reads your chart with the rules of Lal Kitab for reflection and tradition. It does "
                       "not predict or guarantee any outcome and is not medical, legal or financial advice. Do upay "
                       "with faith and common sense; never stop medical treatment for an upay."),
    },
    "hi": {
        "subtitle": "लाल किताब कुंडली (पहला घर मेष), पक्का घर, 9 ऋण और आपके उपाय",
        "rin_card": "आपकी कुंडली के ऋण", "weak_card": "कमज़ोर (नीच) ग्रह", "strong_card": "मज़बूत (उच्च / पक्का घर)",
        "none": "कोई नहीं",
        "pl_h": "लाल किताब कुंडली में आपके ग्रह", "pl_head": ["ग्रह", "घर", "पक्का घर", "स्थिति"],
        "uchch": "उच्च", "neech": "नीच", "in_pakka": "पक्के घर में", "r": " (व)",
        "rin_h": "ऋण और पारिवारिक उपाय", "rin_head": ["ऋण", "कारण", "उपाय"],
        "house": "घर",
        "up_h": "कमज़ोर ग्रहों के उपाय", "up_head": ["ग्रह", "उपाय"],
        "rule_h": "लाल किताब उपाय कैसे करें",
        "rule": "एक उपाय 40 या 43 दिन बिना रुके, दिन के उजाले में करें। एक दिन में दो उपाय न करें। कोई दिन छूट जाए तो पहले दिन से फिर शुरू करें। ऋण के पारिवारिक उपाय सब मिलकर एक ही दिन करें।",
        "no_rin": "आपकी कुंडली में लाल किताब का कोई ऋण नहीं बन रहा।",
        "disclaimer": ("यह रिपोर्ट लाल किताब के नियमों से आपकी कुंडली को परंपरा और मार्गदर्शन के लिए पढ़ती है। यह किसी परिणाम "
                       "की भविष्यवाणी या गारंटी नहीं देती और चिकित्सा, कानूनी या वित्तीय सलाह नहीं है। उपाय श्रद्धा और "
                       "समझदारी से करें; किसी उपाय के लिए इलाज कभी न रोकें।"),
    },
}


def _lang(language: str) -> str:
    return "hi" if language == "hi" else "en"


def _pl(name: str, lang: str) -> str:
    return PLANETS_HI.get(name, name) if lang == "hi" else name


def section_headings(language: str) -> list:
    return SECTIONS[_lang(language)]


def _facts(ev: dict) -> str:
    pl = "; ".join(
        f"{p['planet']} in house {p['house']}{' (retrograde)' if p['retrograde'] else ''}"
        f"{', uchch' if p['dignity'] == 'uchch' else ', neech' if p['dignity'] == 'neech' else ''}"
        f"{', in its pakka ghar' if p['pakka'] else ''}" for p in ev["placements"])
    rin = "; ".join(
        f"{r['en']} formed by " + ", ".join(f"{b['planet']} in house {b['house']}" for b in r["by"])
        + f" -- upay: {r['upay_en']}" for r in ev["rin"]) or "none"
    weak = "; ".join(f"{w}: {PLANET_UPAY[w][0]}" for w in ev["weak"]) or "none"
    together = "; ".join(f"house {h}: {', '.join(v)}" for h, v in ev["by_house"].items() if len(v) > 1) or "none"
    return f"""- Placements (Lal Kitab houses, house 1 = Aries): {pl}
- Planets sharing a house: {together}
- Empty houses: {', '.join(map(str, ev['empty_houses'])) or 'none'}
- Rin formed (with the fixed upay): {rin}
- Weak (neech) planets and their fixed upay: {weak}"""


def build_lal_kitab_prompt(ev: dict, language: str) -> str:
    lang = _lang(language)
    headings = "\n".join(f"## {i}. {h}" for i, h in enumerate(section_headings(lang), 1))
    language_rule = (
        "Write the whole report in simple, warm Hindi (Devanagari). Common words like career, business may stay in "
        "English. Use the headings exactly as given."
        if lang == "hi" else "Write the whole report in clear, warm English. Use the headings exactly as given."
    )
    return f"""You are writing a personal Lal Kitab Kundli report, following the classical rules of Lal Kitab.

Chart facts (already calculated -- use exactly these, never recalculate, never invent other placements):
{_facts(ev)}

Structure (Markdown, exactly these ten headings, in this order):
{headings}

What each section must do:
1. Explain that Lal Kitab keeps Aries as house 1, then summarise this chart: the strongest and weakest planets,
   any rin, and the two or three themes that stand out.
2. One short paragraph per planet (all nine, in the order Sun, Moon, Mars, Mercury, Jupiter, Venus, Saturn, Rahu,
   Ketu): what that planet in that Lal Kitab house tends to bring, with one everyday example.
3. Planets that are uchch or in their pakka ghar, and how the person can use that strength.
4. Each weak planet with its effect and the fixed upay given above (repeat it, do not change it). If none, say so.
5. Each rin with what it means in family life and the fixed family upay given above. If none, say so plainly.
6. Money, career and business from houses 2, 10 and 11 and their planets.
7. Marriage and family from houses 4 and 7, and children from house 5.
8. Gentle health and routine pointers from houses 1, 6 and 8. No disease predictions; say to follow a doctor.
9. 8-10 short bullet points ("- "): Lal Kitab do's and don'ts for this chart (habits, things to keep at home or
   avoid, behaviour with relatives), each tied to a planet above.
10. A simple 43-day plan: which one upay to start first and which next, using only the upay given above.

Length: 1,900-2,600 words in total.

Rules:
- {language_rule}
- Address the reader as "you" / "आप".
- Use "tends to", "may", "can". Never promise outcomes. Never mention death, short life, black magic, serious
  illness or accidents. No fear-based statements. No gemstones; nothing to buy.
- Never write these words anywhere, not even to deny them: "guarantee", "100%", "will definitely", "death", "die",
  "gemstone", "ratna", "AI"; in Hindi: "गारंटी", "मृत्यु", "रत्न", "निश्चित रूप से होगा".
- Do not mention AI, prompts, models or these instructions. No tables, no emojis, no text before the first heading.
"""


def validate_narrative(text: str, language: str) -> str:
    lang = _lang(language)
    if not isinstance(text, str):
        raise ReportMetadataError("lal kitab: narrative is not text")
    start = text.find("## 1.")
    if start < 0:
        raise ReportMetadataError("lal kitab: first section heading missing")
    body = text[start:].strip()
    for i in range(1, len(SECTIONS[lang]) + 1):
        if f"## {i}." not in body:
            raise ReportMetadataError(f"lal kitab: section {i} missing")
    words = len(body.split())
    if words < MIN_WORDS[lang]:
        raise ReportMetadataError(f"lal kitab: narrative too short ({words} words)")
    if _BANNED.search(body):
        raise ReportMetadataError("lal kitab: banned wording in narrative")
    return body


def generate_lal_kitab_narrative(prompt: str, language: str, completion_fn, attempts: int = 2):
    """(validated narrative, last completion). One retry on a contract failure."""
    last_error = None
    for _ in range(attempts):
        completion = completion_fn(prompt)
        try:
            return validate_narrative(completion.content, language), completion
        except ReportMetadataError as exc:
            last_error = exc
    raise last_error


def pdf_components(ev: dict, language: str) -> dict:
    """Cards, tables and notices for generate_pdf_report_weasy, built from evidence only."""
    lang = _lang(language)
    u = UI[lang]
    hi = lang == "hi"
    strong = [p["planet"] for p in ev["placements"] if p["dignity"] == "uchch" or p["pakka"]]
    names = lambda xs: ", ".join(_pl(x, lang) for x in xs) or u["none"]
    cards = [
        {"label": u["rin_card"], "value": ", ".join(r["hi"] if hi else r["en"] for r in ev["rin"]) or u["none"], "detail": ""},
        {"label": u["weak_card"], "value": names(ev["weak"]), "detail": ""},
        {"label": u["strong_card"], "value": names(strong), "detail": ""},
    ]

    def status(p):
        if p["dignity"] == "uchch":
            return u["uchch"]
        if p["dignity"] == "neech":
            return u["neech"]
        return u["in_pakka"] if p["pakka"] else "—"

    tables = [{"heading": u["pl_h"], "headers": u["pl_head"], "rows": [
        [_pl(p["planet"], lang) + (u["r"] if p["retrograde"] else ""), str(p["house"]), str(p["pakka_ghar"]), status(p)]
        for p in ev["placements"]]}]
    if ev["rin"]:
        tables.append({"heading": u["rin_h"], "headers": u["rin_head"], "rows": [
            [r["hi"] if hi else r["en"],
             ", ".join(f"{_pl(b['planet'], lang)} {u['house']} {b['house']}" for b in r["by"]),
             r["upay_hi"] if hi else r["upay_en"]] for r in ev["rin"]]})
    if ev["weak"]:
        tables.append({"heading": u["up_h"], "headers": u["up_head"], "rows": [
            [_pl(w, lang), PLANET_UPAY[w][1 if hi else 0]] for w in ev["weak"]]})
    notices = [{"heading": u["rule_h"], "text": u["rule"]}]
    if not ev["rin"]:
        notices.append({"heading": u["rin_h"], "text": u["no_rin"]})
    return {
        "narrative_style": "plain",
        "report_subtitle": u["subtitle"],
        "result_cards": cards,
        "tables": tables,
        "notices": notices,
    }


def disclaimer(language: str) -> str:
    return UI[_lang(language)]["disclaimer"]
