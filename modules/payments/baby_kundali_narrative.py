"""Baby Janam Kundali report (Rs499): prompt, validation and PDF assembly.

One AI call writes the interpretation under fixed headings; every fact in it comes
from baby_kundali_evidence. The PDF's cards, tables and notices are built here from
the evidence only, so dates and names in them can never be invented by the model.
"""
from __future__ import annotations

import re
from datetime import date

from modules.payments.report_structured_output import ReportMetadataError
from modules.payments.baby_kundali_evidence import PLANETS_HI, WEEKDAYS_HI

SECTIONS = {
    "en": [
        "Your Baby's Birth Chart at a Glance",
        "Nature, Temperament and Natural Talents",
        "Health and Care Pointers",
        "Learning, Education and Future Direction",
        "Bond with Parents and Family",
        "Dasha Roadmap: the First 20 Years",
        "Gand Mool and Dosh: What It Means for Your Baby",
        "Naamkaran and Sanskar Guidance",
        "Simple Remedies and Blessings",
    ],
    "hi": [
        "एक नज़र में शिशु की जन्म कुंडली",
        "स्वभाव, मिज़ाज और स्वाभाविक प्रतिभा",
        "स्वास्थ्य और देखभाल के संकेत",
        "पढ़ाई, शिक्षा और आगे की दिशा",
        "माता-पिता और परिवार से जुड़ाव",
        "दशा रोडमैप: पहले 20 वर्ष",
        "गंड मूल और दोष: शिशु के लिए इसका अर्थ",
        "नामकरण और संस्कार मार्गदर्शन",
        "सरल उपाय और आशीर्वाद",
    ],
}
MIN_WORDS = {"en": 1500, "hi": 1500}
_BANNED = re.compile(
    r"\bguarantee|100\s*%|will definitely|\bAI\b|ChatGPT|OpenAI|\bdeath\b|\bdie\b|short life|alpayu|"
    r"गारंटी|निश्चित रूप से होगा|मृत्यु|अल्पायु|gemstone|ratna|रत्न",
    re.I,
)

UI = {
    "en": {
        "subtitle": "Janam Kundali, Gand Mool check, 20-year dasha roadmap and sanskar muhurat dates",
        "rashi": "Moon sign (Rashi)", "lagna": "Lagna (Ascendant)", "nakshatra": "Birth nakshatra",
        "naamakshar": "Name letter (Naamakshar)", "pada": "pada",
        "naam_detail": "Other letters of this nakshatra: {all}",
        "panchang_h": "Panchang at the time of birth", "p_head": ["Limb", "At birth"],
        "p_rows": ["Vaar (weekday)", "Tithi", "Paksha", "Yoga", "Karana", "Nakshatra"],
        "dasha_h": "Dasha roadmap: first 20 years", "d_head": ["Mahadasha / Antardasha", "Child's age", "Dates"],
        "age": "{y} yr {m} mo", "beyond": " (continues)",
        "sanskar_h": "Personal sanskar muhurat dates", "s_head": ["Sanskar", "Date", "Day", "Nakshatra / Tithi"],
        "more_muhurat": "For other muhurat, visit Jyotishasha.com or download the Jyotishasha app.",
        "visit_site": "Muhurat on Jyotishasha.com", "get_app": "Download the app",
        "consult": "Want a one-to-one discussion with our astrologer? Book an appointment, only ₹2100.",
        "book": "Book on WhatsApp",
        "s_past": "Traditional window has passed", "s_none": "No clean date in the next weeks; check the monthly muhurat page",
        "gand_h": "Gand Mool", "gand_yes": "Your baby's Moon is in {n}, a Gand Mool nakshatra. Traditionally a Gand Mool Shanti puja is done when the Moon returns to {n}, about 27 days after birth{date}. It is a routine, protective ritual; it is not a sign of harm.",
        "gand_date": " (around {d} at your birth place)", "gand_no": "Your baby's Moon is in {n}, which is not a Gand Mool nakshatra. No Gand Mool Shanti is needed.",
        "dosh_h": "Dosh check", "manglik": {"present": "Mangal Dosh: present", "cancelled": "Mangal Dosh: cancelled", "absent": "Mangal Dosh: not present", "unknown": "Mangal Dosh: not assessed"},
        "kaalsarp": {"present": "Kaalsarp Dosh: present", "absent": "Kaalsarp Dosh: not present", "unknown": "Kaalsarp Dosh: not assessed"},
        "dosh_note": "Mangal Dosh matters mainly for marriage matching in adulthood; there is nothing to do for a baby now.",
        "disclaimer": ("This report reads your child's birth chart using classical Vedic astrology for reflection and "
                       "tradition. It does not predict or guarantee any outcome and is not medical advice: for health, "
                       "growth or development always follow your paediatrician. Muhurat dates are calculated for your "
                       "birth place; confirm the exact time with your family pandit."),
    },
    "hi": {
        "subtitle": "जन्म कुंडली, गंड मूल जाँच, 20 वर्ष का दशा रोडमैप और संस्कार मुहूर्त तिथियाँ",
        "rashi": "चंद्र राशि", "lagna": "लग्न", "nakshatra": "जन्म नक्षत्र",
        "naamakshar": "नामाक्षर", "pada": "चरण",
        "naam_detail": "इस नक्षत्र के दूसरे अक्षर: {all}",
        "panchang_h": "जन्म के समय का पंचांग", "p_head": ["अंग", "जन्म के समय"],
        "p_rows": ["वार", "तिथि", "पक्ष", "योग", "करण", "नक्षत्र"],
        "dasha_h": "दशा रोडमैप: पहले 20 वर्ष", "d_head": ["महादशा / अंतर्दशा", "बच्चे की आयु", "तिथियाँ"],
        "age": "{y} वर्ष {m} माह", "beyond": " (आगे जारी)",
        "sanskar_h": "शिशु के लिए संस्कार मुहूर्त तिथियाँ", "s_head": ["संस्कार", "तिथि", "वार", "नक्षत्र / तिथि"],
        "more_muhurat": "दूसरे मुहूर्त के लिए Jyotishasha.com देखें या Jyotishasha ऐप डाउनलोड करें।",
        "visit_site": "Jyotishasha.com पर मुहूर्त", "get_app": "ऐप डाउनलोड करें",
        "consult": "हमारे ज्योतिषी से एक-से-एक बात करनी है? अपॉइंटमेंट बुक करें, सिर्फ़ ₹2100।",
        "book": "WhatsApp पर बुक करें",
        "s_past": "परंपरागत समय निकल चुका है", "s_none": "आने वाले हफ़्तों में शुद्ध तिथि नहीं; मासिक मुहूर्त पेज देखें",
        "gand_h": "गंड मूल", "gand_yes": "शिशु का चंद्रमा {n} नक्षत्र में है, जो गंड मूल नक्षत्र है। परंपरा से जन्म के लगभग 27 दिन बाद, जब चंद्रमा फिर {n} में आता है, गंड मूल शांति पूजा की जाती है{date}। यह एक सामान्य, रक्षात्मक विधि है; इसमें डरने की कोई बात नहीं।",
        "gand_date": " (आपके जन्म स्थान पर लगभग {d})", "gand_no": "शिशु का चंद्रमा {n} नक्षत्र में है, जो गंड मूल नक्षत्र नहीं है। गंड मूल शांति की ज़रूरत नहीं।",
        "dosh_h": "दोष जाँच", "manglik": {"present": "मंगल दोष: है", "cancelled": "मंगल दोष: भंग (रद्द)", "absent": "मंगल दोष: नहीं है", "unknown": "मंगल दोष: आकलन नहीं"},
        "kaalsarp": {"present": "कालसर्प दोष: है", "absent": "कालसर्प दोष: नहीं है", "unknown": "कालसर्प दोष: आकलन नहीं"},
        "dosh_note": "मंगल दोष मुख्य रूप से बड़े होने पर विवाह मिलान में देखा जाता है; शिशु के लिए अभी कुछ करने की ज़रूरत नहीं।",
        "disclaimer": ("यह रिपोर्ट शास्त्रीय वैदिक ज्योतिष से शिशु की जन्म कुंडली को परंपरा और मार्गदर्शन के लिए पढ़ती है। "
                       "यह किसी परिणाम की भविष्यवाणी या गारंटी नहीं देती और चिकित्सा सलाह नहीं है: स्वास्थ्य, विकास और "
                       "टीकाकरण के लिए हमेशा अपने बाल रोग विशेषज्ञ की सलाह मानें। मुहूर्त तिथियाँ आपके जन्म स्थान के लिए "
                       "निकाली गई हैं; सटीक समय अपने पारिवारिक पंडित जी से पक्का करें।"),
    },
}


def _lang(language: str) -> str:
    return "hi" if language == "hi" else "en"


def _pl(name: str, lang: str) -> str:
    return PLANETS_HI.get(name, name) if lang == "hi" else name


def section_headings(language: str) -> list:
    return SECTIONS[_lang(language)]


def _facts(ev: dict, lang: str) -> str:
    m, p = ev["moon"], ev["birth_panchang"]
    yogs = ", ".join(f"{y['en']}{' (' + y['strength'] + ')' if y['strength'] else ''}" for y in ev["yogs"]) or "none"
    dasha = "; ".join(
        f"{d['lord']} mahadasha from age {d['age_from'][0]}y{d['age_from'][1]}m to {d['age_to'][0]}y{d['age_to'][1]}m"
        f" (antardashas: {', '.join(d['antardashas'])})" for d in ev["dasha"])
    planets = "; ".join(f"{x['name']} in {x['sign']} (house {x['house']})" for x in ev["planets"])
    sanskar = "; ".join(
        f"{s['en']}: " + (", ".join(f"{d['date']} ({d['weekday']})" for d in s["dates"]) if s["dates"] else s["status"])
        for s in ev["sanskar"])
    gand = (f"YES, Moon in {m['nakshatra']} (Gand Mool). Shanti puja around {ev['gand_mool']['shanti_date'] or 'the 27th day'}."
            if ev["gand_mool"]["present"] else "No")
    return f"""- Lagna: {ev['lagna']['sign']}
- Moon sign (Rashi): {m['sign']}
- Birth nakshatra: {m['nakshatra']} pada {m['pada']} (nakshatra lord {m['lord']})
- Name letter (naamakshar): {ev['naamakshar']['en']} / {ev['naamakshar']['hi']} (all four of this nakshatra: {', '.join(ev['naamakshar']['all_en'])})
- Birth panchang: {p['weekday']}, {p['paksha']} {p['tithi']}, yoga {p['yoga']}, karana {p['karan']}
- Planets: {planets}
- Active yogas: {yogs}
- Gand Mool: {gand}
- Mangal Dosh: {ev['dosh']['manglik']}; Kaalsarp Dosh: {ev['dosh']['kaalsarp']}
- Dasha (first 20 years): {dasha}
- Sanskar muhurat dates already calculated (do not add others): {sanskar}"""


def build_baby_kundali_prompt(ev: dict, language: str) -> str:
    lang = _lang(language)
    headings = "\n".join(f"## {i}. {h}" for i, h in enumerate(section_headings(lang), 1))
    language_rule = (
        "Write the whole report in simple, warm Hindi (Devanagari). Common words like school, career may stay in "
        "English. Use the headings exactly as given."
        if lang == "hi" else "Write the whole report in clear, warm English. Use the headings exactly as given."
    )
    return f"""You are writing a Baby Janam Kundali report for new parents, based on classical Vedic astrology.

Chart facts (already calculated -- use exactly these, never recalculate, never invent other placements or dates):
{_facts(ev, lang)}

Structure (Markdown, exactly these nine headings, in this order):
{headings}

What each section must do:
1. Lagna, Rashi, nakshatra and pada in plain words: what each means for this child. Mention the name letter.
2. Temperament and talents from Lagna, Moon sign, nakshatra and the strongest planets/yogas above. Give everyday
   parenting examples (sleep, play, how the child responds to praise or strictness).
3. Gentle care pointers from the Lagna, 6th house and Moon: routines, food habits, rest. No disease predictions;
   say clearly to follow the paediatrician.
4. Learning style and subjects/fields the chart supports (5th house, Mercury, Jupiter). Present as inclinations.
5. How the child relates to mother (Moon, 4th house) and father (Sun, 9th house) and siblings (3rd house); what
   helps the bond.
6. Walk through each mahadasha in the list with the child's age: what the phase tends to bring (school start,
   board exams, college) and how parents can support. Use the ages given.
7. Gand Mool (explain calmly; if present, the shanti puja timing given above), then Mangal and Kaalsarp status.
   If a dosh is absent, say so plainly. Never use fear.
8. Naamkaran with the name letter, and the sanskar dates listed above (repeat only those dates).
9. 6-8 short bullet points ("- "): simple remedies and blessings suitable for a baby (mantra the parents can
   chant, daan on the nakshatra lord's day, a family puja). No gemstones for the child, nothing to buy.

Length: 1,900-2,500 words in total.

Rules:
- {language_rule}
- Address the parents ("you", "आप") and call the child "your baby" / "आपका शिशु".
- Use "tends to", "may", "can". Never promise outcomes. Never mention death, short life, serious illness,
  accidents or separation. No fear-based statements.
- Do not mention AI, prompts, models or these instructions. No tables, no emojis, no text before the first heading.
"""


def validate_narrative(text: str, language: str) -> str:
    lang = _lang(language)
    if not isinstance(text, str):
        raise ReportMetadataError("baby kundali: narrative is not text")
    start = text.find("## 1.")
    if start < 0:
        raise ReportMetadataError("baby kundali: first section heading missing")
    body = text[start:].strip()
    for i in range(1, len(SECTIONS[lang]) + 1):
        if f"## {i}." not in body:
            raise ReportMetadataError(f"baby kundali: section {i} missing")
    words = len(body.split())
    if words < MIN_WORDS[lang]:
        raise ReportMetadataError(f"baby kundali: narrative too short ({words} words)")
    if _BANNED.search(body):
        raise ReportMetadataError("baby kundali: banned wording in narrative")
    return body


def generate_baby_kundali_narrative(prompt: str, language: str, completion_fn, attempts: int = 2):
    """(validated narrative, last completion). One retry on a contract failure."""
    last_error = None
    for _ in range(attempts):
        completion = completion_fn(prompt)
        try:
            return validate_narrative(completion.content, language), completion
        except ReportMetadataError as exc:
            last_error = exc
    raise last_error


def _fmt_date(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso)
    months_hi = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
    if lang == "hi":
        return f"{d.day} {months_hi[d.month - 1]} {d.year}"
    return d.strftime("%d %b %Y").lstrip("0")


SITE_MUHURAT_URL = {"en": "https://www.jyotishasha.com/panchang/muhurat", "hi": "https://www.jyotishasha.com/hi/panchang/muhurat"}
# Paid astrologer consultation booking page (modules/consultation, website /consultation).
CONSULT_BOOKING_URL = {"en": "https://www.jyotishasha.com/consultation", "hi": "https://www.jyotishasha.com/hi/consultation"}


def sanskar_cta(lang: str) -> dict:
    """Box under the sanskar dates: more muhurat on the site/app + paid astrologer appointment."""
    from app_config import JYOTISHASHA_PLAY_STORE_URL
    u = UI[lang]
    return {"lines": [
        {"text": u["more_muhurat"], "links": [{"text": u["visit_site"], "url": SITE_MUHURAT_URL[lang]},
                                              {"text": u["get_app"], "url": JYOTISHASHA_PLAY_STORE_URL}]},
        {"text": u["consult"], "links": [{"text": u["book"], "url": CONSULT_BOOKING_URL[lang]}]},
    ]}


def pdf_components(ev: dict, language: str) -> dict:
    """Cards, tables and notices for generate_pdf_report_weasy, built from evidence only."""
    from services.panchang_engine import TITHI_NAMES_HI, YOGAS_HI, KARAN_HI, PAKSHA_HI
    from services.muhurth_engine import NAKSHATRA_HI as NAKSHATRAS_HI, TITHI_HI as TITHI_BY_NAME_HI

    lang = _lang(language)
    u = UI[lang]
    m, p = ev["moon"], ev["birth_panchang"]
    hi = lang == "hi"
    nak = m["nakshatra_hi"] if hi else m["nakshatra"]
    cards = [
        {"label": u["rashi"], "value": m["sign_hi"] if hi else m["sign"], "detail": ""},
        {"label": u["lagna"], "value": ev["lagna"]["sign_hi"] if hi else ev["lagna"]["sign"], "detail": ""},
        {"label": u["nakshatra"], "value": f"{nak}, {u['pada']} {m['pada']}", "detail": ""},
        {"label": u["naamakshar"], "value": f"{ev['naamakshar']['hi']} ({ev['naamakshar']['en']})",
         "detail": u["naam_detail"].format(all=", ".join(ev["naamakshar"]["all_hi" if hi else "all_en"]))},
    ]
    tithi_hi = TITHI_NAMES_HI[p["tithi_number"] - 1] if hi else p["tithi"]
    panchang_vals = [
        WEEKDAYS_HI.get(p["weekday"], p["weekday"]) if hi else p["weekday"], tithi_hi,
        PAKSHA_HI.get(p["paksha"], p["paksha"]) if hi else p["paksha"],
        YOGAS_HI.get(p["yoga"], p["yoga"]) if hi else p["yoga"],
        KARAN_HI.get(p["karan"], p["karan"]) if hi else p["karan"],
        f"{nak} ({u['pada']} {m['pada']})",
    ]
    tables = [{"heading": u["panchang_h"], "headers": u["p_head"], "rows": [[a, b] for a, b in zip(u["p_rows"], panchang_vals)]}]

    def age(a):
        return u["age"].format(y=a[0], m=a[1])
    tables.append({"heading": u["dasha_h"], "headers": u["d_head"], "rows": [
        [f"{_pl(d['lord'], lang)} / {_pl(a['planet'], lang)}", f"{age(a['age_from'])} – {age(a['age_to'])}",
         f"{_fmt_date(a['start'], lang)} – {_fmt_date(a['end'], lang)}"]
        for d in ev["dasha"] for a in d["periods"]]})

    s_rows = []
    for s in ev["sanskar"]:
        name = s["hi"] if hi else s["en"]
        if s["dates"]:
            for d in s["dates"]:
                s_rows.append([name, _fmt_date(d["date"], lang), WEEKDAYS_HI.get(d["weekday"], d["weekday"]) if hi else d["weekday"],
                               f"{NAKSHATRAS_HI.get(d['nakshatra'], d['nakshatra'])} / {TITHI_BY_NAME_HI.get(d['tithi'], d['tithi'])}"
                               if hi else f"{d['nakshatra']} / {d['tithi']}"])
        else:
            s_rows.append([name, u["s_past"] if s["status"] == "past" else u["s_none"], "", ""])
    tables.append({"heading": u["sanskar_h"], "headers": u["s_head"], "rows": s_rows,
                   "cta": sanskar_cta(lang)})

    g = ev["gand_mool"]
    if g["present"]:
        when = u["gand_date"].format(d=_fmt_date(g["shanti_date"], lang)) if g["shanti_date"] else ""
        gand_text = u["gand_yes"].format(n=nak, date=when)
    else:
        gand_text = u["gand_no"].format(n=nak)
    dosh_text = f"{u['manglik'][ev['dosh']['manglik']]}. {u['kaalsarp'][ev['dosh']['kaalsarp']]}. {u['dosh_note']}"
    notices = [{"heading": u["gand_h"], "text": gand_text}, {"heading": u["dosh_h"], "text": dosh_text}]
    return {
        "narrative_style": "plain",
        "report_subtitle": u["subtitle"],
        "result_cards": cards,
        "tables": tables,
        "notices": notices,
    }


def disclaimer(language: str) -> str:
    return UI[_lang(language)]["disclaimer"]
