"""Lal Kitab Varshphal 2027 report (Rs199): deterministic annual chart, prompt, validation, PDF parts.

The varshphal table was supplied by suvi on 13-12-2026 (12-year cycle; age N uses row
((N-1) % 12) + 1). Row 12 as supplied repeated 10 and missed 7; natal khana 8 was set to 7 so
every row is a 1..12 permutation. Not verified against the 1952 book: never label it as such.
Keep in step with jyotishasha-frontend lib/lalKitab.ts (VARSHPHAL_TABLE).
"""
from __future__ import annotations

import re
from datetime import date

from modules.payments.lal_kitab_evidence import (
    PLANET_UPAY, PLANETS_HI, SIGNS, LalKitabEvidenceError, build_lal_kitab_evidence,
)
from modules.payments.report_structured_output import ReportMetadataError

PRODUCT_SLUG = "lal_kitab_varshphal_2027"
YEAR = 2027

VARSHPHAL_TABLE = [
    [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
    [4, 9, 12, 7, 11, 3, 10, 5, 6, 1, 2, 8],
    [9, 12, 7, 10, 3, 8, 1, 11, 2, 4, 6, 5],
    [10, 7, 1, 2, 6, 11, 4, 12, 8, 9, 5, 3],
    [7, 10, 4, 1, 8, 12, 9, 3, 11, 2, 5, 6],
    [3, 5, 8, 11, 12, 1, 6, 4, 7, 9, 10, 2],
    [8, 11, 6, 9, 1, 2, 3, 7, 10, 12, 4, 5],
    [5, 1, 11, 6, 9, 7, 12, 2, 3, 8, 10, 4],
    [12, 8, 2, 3, 4, 5, 11, 6, 1, 7, 9, 10],
    [2, 6, 5, 12, 10, 4, 8, 9, 11, 3, 1, 7],
    [11, 3, 9, 8, 7, 10, 2, 1, 4, 5, 12, 6],
    [6, 4, 10, 5, 2, 9, 3, 7, 12, 11, 8, 1],
]


def varshphal_age(dob: str, year: int = YEAR) -> int:
    age = year - int(str(dob)[:4]) + 1
    if not 1 <= age <= 120:
        raise LalKitabEvidenceError("birth year outside the varshphal range")
    return age


def varshphal_house(natal_house: int, age: int) -> int:
    return VARSHPHAL_TABLE[(age - 1) % 12][natal_house - 1]


def build_varshphal_evidence(kundali: dict, dob: str, year: int = YEAR) -> dict:
    natal = build_lal_kitab_evidence(kundali)
    age = varshphal_age(dob, year)
    moved = {"planets": [{"name": p["planet"], "sign": SIGNS[varshphal_house(p["house"], age) - 1],
                          "retrograde": p["retrograde"]} for p in natal["placements"]]}
    annual = build_lal_kitab_evidence(moved)
    natal_house = {p["planet"]: p["house"] for p in natal["placements"]}
    for p in annual["placements"]:
        p["natal_house"] = natal_house[p["planet"]]
    return {"year": year, "age": age, "natal": natal, "annual": annual}


SECTIONS = {
    "en": [
        "Your Varshphal 2027 at a Glance",
        "Planet by Planet: Where Each Planet Sits This Year",
        "Money, Work and Business in 2027",
        "Family, Marriage and Children in 2027",
        "Health and Daily Habits in 2027",
        "Planets to Watch This Year and Their Upay",
        "Do's and Don'ts for 2027",
        "Your Upay Plan for 2027",
    ],
    "hi": [
        "एक नज़र में आपका वर्षफल 2027",
        "ग्रह-दर-ग्रह: इस साल कौन-सा ग्रह कहाँ",
        "2027 में धन, काम और व्यापार",
        "2027 में परिवार, विवाह और संतान",
        "2027 में स्वास्थ्य और दिनचर्या",
        "इस साल ध्यान देने वाले ग्रह और उनके उपाय",
        "2027 के लिए क्या करें, क्या न करें",
        "2027 का आपका उपाय प्लान",
    ],
}
MIN_WORDS = {"en": 1200, "hi": 1200}
_BANNED = re.compile(
    r"\bguarantee|100\s*%|will definitely|\bAI\b|ChatGPT|OpenAI|\bdeath\b|\bdie\b|short life|black magic|1952|"
    r"गारंटी|निश्चित रूप से होगा|मृत्यु|अल्पायु|काला जादू|gemstone|ratna|रत्न",
    re.I,
)

UI = {
    "en": {
        "subtitle": "Lal Kitab annual chart for the year starting on your 2027 birthday",
        "age_card": "Running age in 2027", "weak_card": "Weak (neech) planets this year",
        "strong_card": "Strong (uchch / pakka ghar) this year", "none": "None",
        "pl_h": "Your planets: birth house and 2027 house", "pl_head": ["Planet", "Birth house", "2027 house", "Status in 2027"],
        "uchch": "Uchch (strong)", "neech": "Neech (weak)", "in_pakka": "In pakka ghar", "r": " (R)",
        "up_h": "Upay for this year's weak planets", "up_head": ["Planet", "Upay"],
        "rule_h": "How to do Lal Kitab upay",
        "rule": "Do one upay for 40 or 43 days without a break, in daylight. Do not do two upay on the same day. If a day is missed, start again from day 1.",
        "period_h": "Which year this report covers",
        "period": "This varshphal runs from your birthday in 2027 to your birthday in 2028 (your {age} year of life).",
        "disclaimer": ("This report reads your annual chart with the rules of Lal Kitab for reflection and tradition. It "
                       "does not predict or guarantee any outcome and is not medical, legal or financial advice. Do "
                       "upay with faith and common sense; never stop medical treatment for an upay."),
    },
    "hi": {
        "subtitle": "आपके 2027 के जन्मदिन से शुरू होने वाले वर्ष की लाल किताब सालाना कुंडली",
        "age_card": "2027 में चलती आयु", "weak_card": "इस साल कमज़ोर (नीच) ग्रह",
        "strong_card": "इस साल मज़बूत (उच्च / पक्का घर)", "none": "कोई नहीं",
        "pl_h": "आपके ग्रह: जन्म का घर और 2027 का घर", "pl_head": ["ग्रह", "जन्म का घर", "2027 का घर", "2027 में स्थिति"],
        "uchch": "उच्च", "neech": "नीच", "in_pakka": "पक्के घर में", "r": " (व)",
        "up_h": "इस साल के कमज़ोर ग्रहों के उपाय", "up_head": ["ग्रह", "उपाय"],
        "rule_h": "लाल किताब उपाय कैसे करें",
        "rule": "एक उपाय 40 या 43 दिन बिना रुके, दिन के उजाले में करें। एक दिन में दो उपाय न करें। कोई दिन छूट जाए तो पहले दिन से फिर शुरू करें।",
        "period_h": "यह रिपोर्ट किस अवधि की है",
        "period": "यह वर्षफल 2027 के आपके जन्मदिन से 2028 के जन्मदिन तक का है (जीवन का {age}वां वर्ष)।",
        "disclaimer": ("यह रिपोर्ट लाल किताब के नियमों से आपकी सालाना कुंडली को परंपरा और मार्गदर्शन के लिए पढ़ती है। यह "
                       "किसी परिणाम की भविष्यवाणी या गारंटी नहीं देती और चिकित्सा, कानूनी या वित्तीय सलाह नहीं है। उपाय "
                       "श्रद्धा और समझदारी से करें; किसी उपाय के लिए इलाज कभी न रोकें।"),
    },
}


def _lang(language: str) -> str:
    return "hi" if language == "hi" else "en"


def _pl(name: str, lang: str) -> str:
    return PLANETS_HI.get(name, name) if lang == "hi" else name


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def build_varshphal_prompt(ev: dict, language: str) -> str:
    lang = _lang(language)
    a = ev["annual"]
    pl = "; ".join(
        f"{p['planet']} moves from birth house {p['natal_house']} to house {p['house']}"
        f"{', uchch' if p['dignity'] == 'uchch' else ', neech' if p['dignity'] == 'neech' else ''}"
        f"{', in its pakka ghar' if p['pakka'] else ''}" for p in a["placements"])
    weak = "; ".join(f"{w}: {PLANET_UPAY[w][0]}" for w in a["weak"]) or "none"
    together = "; ".join(f"house {h}: {', '.join(v)}" for h, v in a["by_house"].items() if len(v) > 1) or "none"
    headings = "\n".join(f"## {i}. {h}" for i, h in enumerate(SECTIONS[lang], 1))
    language_rule = (
        "Write the whole report in simple, warm Hindi (Devanagari). Common words like career, business may stay in "
        "English. Use the headings exactly as given."
        if lang == "hi" else "Write the whole report in clear, warm English. Use the headings exactly as given."
    )
    return f"""You are writing a personal Lal Kitab Varshphal (annual chart) report for the year {ev['year']}.

Chart facts (already calculated -- use exactly these, never recalculate, never invent other placements):
- The year runs from the person's birthday in {ev['year']} to the birthday in {ev['year'] + 1}; running age {ev['age']}.
- Annual placements (Lal Kitab houses, house 1 = Aries): {pl}
- Planets sharing a house this year: {together}
- Empty houses this year: {', '.join(map(str, a['empty_houses'])) or 'none'}
- Weak (neech) planets this year and their fixed upay: {weak}

Structure (Markdown, exactly these eight headings, in this order):
{headings}

What each section must do:
1. Summarise the year: the strongest and weakest planets this year and the two or three themes that stand out.
2. One short paragraph per planet (all nine, Sun to Ketu): what its move into this year's house tends to bring.
3. Money, work and business from houses 2, 10 and 11 this year.
4. Family and marriage from houses 4 and 7, children from house 5, this year.
5. Gentle health and routine pointers from houses 1, 6 and 8. No disease predictions; say to follow a doctor.
6. Each weak planet this year with the fixed upay given above (repeat it, do not change it). If none, say so.
7. 8 short bullet points ("- "): do's and don'ts for this year, each tied to a planet above.
8. A simple plan: which one upay to start first this year and which next, using only the upay given above.

Length: 1,500-2,100 words in total.

Rules:
- {language_rule}
- Address the reader as "you" / "आप". Talk about "this year", never about specific dates or months.
- Use "tends to", "may", "can". Never promise outcomes. Never mention death, short life, black magic, serious
  illness or accidents. No fear-based statements. No gemstones; nothing to buy. Do not mention any book edition.
- Never write these words anywhere, not even to deny them: "guarantee", "100%", "will definitely", "death", "die",
  "gemstone", "ratna", "AI"; in Hindi: "गारंटी", "मृत्यु", "रत्न", "निश्चित रूप से होगा".
- Do not mention AI, prompts, models or these instructions. No tables, no emojis, no text before the first heading.
"""


def validate_narrative(text: str, language: str) -> str:
    lang = _lang(language)
    if not isinstance(text, str):
        raise ReportMetadataError("lal kitab varshphal: narrative is not text")
    start = text.find("## 1.")
    if start < 0:
        raise ReportMetadataError("lal kitab varshphal: first section heading missing")
    body = text[start:].strip()
    for i in range(1, len(SECTIONS[lang]) + 1):
        if f"## {i}." not in body:
            raise ReportMetadataError(f"lal kitab varshphal: section {i} missing")
    words = len(body.split())
    if words < MIN_WORDS[lang]:
        raise ReportMetadataError(f"lal kitab varshphal: narrative too short ({words} words)")
    if _BANNED.search(body):
        raise ReportMetadataError("lal kitab varshphal: banned wording in narrative")
    return body


def generate_varshphal_narrative(prompt: str, language: str, completion_fn, attempts: int = 2):
    last_error = None
    for _ in range(attempts):
        completion = completion_fn(prompt)
        try:
            return validate_narrative(completion.content, language), completion
        except ReportMetadataError as exc:
            last_error = exc
    raise last_error


def chart_planets(ev: dict) -> list:
    """Planets for generate_kundali_drawing with lagna_rashi=1 (annual houses)."""
    return [{"name": p["planet"], "house": p["house"]} for p in ev["annual"]["placements"]]


def pdf_components(ev: dict, language: str) -> dict:
    lang = _lang(language)
    u = UI[lang]
    a = ev["annual"]
    strong = [p["planet"] for p in a["placements"] if p["dignity"] == "uchch" or p["pakka"]]
    names = lambda xs: ", ".join(_pl(x, lang) for x in xs) or u["none"]
    age_label = str(ev["age"]) if lang == "hi" else _ordinal(ev["age"])
    cards = [
        {"label": u["age_card"], "value": str(ev["age"]), "detail": ""},
        {"label": u["weak_card"], "value": names(a["weak"]), "detail": ""},
        {"label": u["strong_card"], "value": names(strong), "detail": ""},
    ]

    def status(p):
        if p["dignity"] == "uchch":
            return u["uchch"]
        if p["dignity"] == "neech":
            return u["neech"]
        return u["in_pakka"] if p["pakka"] else "—"

    tables = [{"heading": u["pl_h"], "headers": u["pl_head"], "rows": [
        [_pl(p["planet"], lang) + (u["r"] if p["retrograde"] else ""), str(p["natal_house"]), str(p["house"]), status(p)]
        for p in a["placements"]]}]
    if a["weak"]:
        tables.append({"heading": u["up_h"], "headers": u["up_head"], "rows": [
            [_pl(w, lang), PLANET_UPAY[w][1 if lang == "hi" else 0]] for w in a["weak"]]})
    notices = [{"heading": u["period_h"], "text": u["period"].format(age=age_label)},
               {"heading": u["rule_h"], "text": u["rule"]}]
    return {"narrative_style": "plain", "report_subtitle": u["subtitle"], "result_cards": cards,
            "tables": tables, "notices": notices}


def disclaimer(language: str) -> str:
    return UI[_lang(language)]["disclaimer"]
