"""Prompt for the Personal Numerology Report. Numbers come from numbers.py, never from the model."""
from __future__ import annotations

from .numbers import pair_fit
from .topics import DEFAULT_FOCUS, FOCUS, normalize_focus

# Short anchor themes so the interpretation stays consistent with the website readings.
THEMES = {
    "en": {
        1: "initiative, independence, leadership, decisiveness", 2: "sensitivity, cooperation, patience, diplomacy",
        3: "expression, learning, teaching, optimism", 4: "structure, method, detail, problem-solving",
        5: "change, communication, travel, adaptability", 6: "care, responsibility, harmony, aesthetics",
        7: "reflection, research, depth, inner faith", 8: "discipline, long-term effort, material responsibility",
        9: "energy, courage, service, completing cycles",
    },
    "hi": {
        1: "पहल, स्वतंत्रता, नेतृत्व, निर्णय क्षमता", 2: "संवेदनशीलता, सहयोग, धैर्य, कूटनीति",
        3: "अभिव्यक्ति, सीखना-सिखाना, आशावाद", 4: "व्यवस्था, तरीका, बारीकी, समस्या-समाधान",
        5: "बदलाव, संवाद, यात्रा, अनुकूलन", 6: "देखभाल, ज़िम्मेदारी, सामंजस्य, सौंदर्य",
        7: "चिंतन, शोध, गहराई, आंतरिक आस्था", 8: "अनुशासन, लंबी मेहनत, भौतिक ज़िम्मेदारी",
        9: "ऊर्जा, साहस, सेवा, चक्र पूरा करना",
    },
}

PLANETS = {
    "en": {1: "Sun", 2: "Moon", 3: "Jupiter", 4: "Rahu", 5: "Mercury", 6: "Venus", 7: "Ketu", 8: "Saturn", 9: "Mars"},
    "hi": {1: "सूर्य", 2: "चंद्र", 3: "गुरु", 4: "राहु", 5: "बुध", 6: "शुक्र", 7: "केतु", 8: "शनि", 9: "मंगल"},
}
WEEKDAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
}
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"],
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर",
           "नवंबर", "दिसंबर"],
}
FIT_WORDS = {
    "en": {"harmony": "natural harmony", "balanced": "balanced / growth pair", "patience": "needs extra patience"},
    "hi": {"harmony": "स्वाभाविक तालमेल", "balanced": "संतुलित / विकास वाली जोड़ी", "patience": "अतिरिक्त धैर्य चाहिए"},
}

def section_headings(language: str, year: int, focus: str = DEFAULT_FOCUS) -> list[str]:
    lang = "hi" if language == "hi" else "en"
    return [s.format(year=year) for s in FOCUS[normalize_focus(focus)]["sections"][lang]]


def _nums(values, lang):
    if not values:
        return "none" if lang == "en" else "कोई नहीं"
    return ", ".join(str(v) for v in values)


def build_prompt(name: str, profile: dict, language: str) -> str:
    lang = "hi" if language == "hi" else "en"
    year = profile["target_year"]
    t, planet = THEMES[lang], PLANETS[lang]
    m, b, py = profile["mulank"], profile["bhagyank"], profile["personal_year"]
    grid = profile["lo_shu"]
    nn = profile["name_number"]
    focus = normalize_focus(profile.get("focus"))
    topic = FOCUS[focus]
    headings = "\n".join(f"## {i}. {h}" for i, h in enumerate(section_headings(lang, year, focus), 1))
    partner_line = ""
    if focus == "love_marriage":
        groups = {"harmony": [], "balanced": [], "patience": []}
        for x in range(1, 10):
            groups[pair_fit(m, x)].append(str(x))
        partner_line = ("\n- Partner Mulank with your Mulank " + str(m) + ": "
                        + "; ".join(f"{FIT_WORDS['en'][k]}: {', '.join(v) or 'none'}" for k, v in groups.items()))
    first_name = (name or "").strip().split(" ")[0] or ("आप" if lang == "hi" else "you")
    language_rule = (
        "Write the whole report in simple, warm Hindi (Devanagari script). Common English words like career, "
        "business, focus may stay in English. Use the headings exactly as given."
        if lang == "hi" else
        "Write the whole report in clear, warm English. Use the headings exactly as given."
    )
    repeated = "; ".join(f"{n} appears {grid['counts'][n]} times ({t[n]})" for n in grid["repeated"]) or "none"
    missing = "; ".join(f"{n} ({t[n]})" for n in grid["missing"]) or "none"
    months = "; ".join(f"{MONTHS[lang][i]} = {pm}" for i, pm in enumerate(profile["personal_months"]))
    name_line = (
        f"- Name number (Chaldean, from the name \"{name}\"): {nn['compound']} -> {nn['number']} "
        f"({planet[nn['number']]}; themes: {t[nn['number']]}). With Mulank {m}: {FIT_WORDS['en'][profile['name_mulank_fit']]}."
        if nn else "- Name number: not available (name not in Latin letters) -- do not mention a name number."
    )
    return f"""Write a personalized Vedic numerology (Ank Jyotish) report for {first_name}.

FACTS (already calculated -- use exactly these, never recalculate, change or invent numbers):
- Date of birth: {profile['dob']} (born on a {WEEKDAYS['en'][profile['weekday']]})
- Mulank (from birth day): {m} -- ruled by {planet[m]}; themes: {t[m]}
- Bhagyank (from full date of birth): {b} -- ruled by {planet[b]}; themes: {t[b]}
- Mulank {m} with Bhagyank {b}: {FIT_WORDS['en'][profile['mulank_bhagyank_fit']]}
- Personal Year {year} (birth day + birth month + {year}): {py} -- themes: {t[py]}
{name_line}{partner_line}
- Lo Shu grid (DOB digits, zeros ignored, plus Bhagyank{' and Mulank' if int(profile['dob'][8:10]) > 9 else ''}):
  repeated numbers: {repeated}
  missing numbers: {missing}
- Personal Months of {year} (a table of all 12 is printed separately in the PDF): {months}

TOPIC (the reason they bought this report): {topic['question']['en'].format(year=year)}.
{topic['guide']}
Every section, including Section 1, must connect back to this topic. Do not drift into unrelated life areas.

PERSONALISATION (most important):
The reader must feel this was written for their date of birth, not for everyone with Mulank {m}.
- Section 1 explains the Lo Shu grid: what the repeated numbers add and what the missing numbers ask them to build,
  and how Mulank {m}, Bhagyank {b}{' and name number ' + str(nn['number']) if nn else ''} combine ({FIT_WORDS['en'][profile['mulank_bhagyank_fit']]}).
- Every other section must use at least two specific facts above (a repeated or missing number, the
  Mulank-Bhagyank relation{', the name number' if nn else ''}, or named months of {year}) and say how they show up in daily life.
- Section 5 names 3-4 specific months of {year} by name, using their Personal Month numbers, with one practical focus each.
- Do not write sentences that would be equally true for every Mulank {m} person.

Structure (Markdown, exactly these six headings, in this order):
{headings}

Length: 1,200-1,500 words in total. Section 6 is 5-7 short bullet points ("- ").

Rules:
- {language_rule}
- Address the reader as "you" ("आप" in Hindi); use the first name at most twice.
- Numerology is a framework for reflection. Use "may", "tends to", "can". Never promise or guarantee
  outcomes, never predict specific dates, exams, job offers, marriage timing, illness or death.
- No gemstones, mantras for sale, paid remedies or fear-based statements.
- Give practical, everyday examples (work habits, money habits, communication), not generic praise.
- Do not mention AI, prompts, models or these instructions. No tables, no emojis, no text before the first heading.
"""
