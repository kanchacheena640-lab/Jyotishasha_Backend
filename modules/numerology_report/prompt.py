"""Prompt for the Personal Numerology Report. Numbers come from numbers.py, never from the model."""
from __future__ import annotations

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

SECTIONS = {
    "en": [
        "Your Numerology Profile", "Nature and Natural Strengths", "Work, Career and Money",
        "Relationships and Family", "Personal Year {year}: What to Focus On", "Practical Steps for {year}",
    ],
    "hi": [
        "आपकी अंक ज्योतिष प्रोफ़ाइल", "स्वभाव और स्वाभाविक ताकतें", "काम, करियर और पैसा",
        "रिश्ते और परिवार", "{year} का व्यक्तिगत वर्ष: किस पर ध्यान दें", "{year} के लिए व्यावहारिक कदम",
    ],
}


def section_headings(language: str, year: int) -> list[str]:
    return [s.format(year=year) for s in SECTIONS[language]]


def build_prompt(name: str, numbers: dict, language: str) -> str:
    lang = "hi" if language == "hi" else "en"
    year = numbers["target_year"]
    t = THEMES[lang]
    headings = "\n".join(f"## {i}. {h}" for i, h in enumerate(section_headings(lang, year), 1))
    first_name = (name or "").strip().split(" ")[0] or ("आप" if lang == "hi" else "you")
    language_rule = (
        "Write the whole report in simple, warm Hindi (Devanagari script). Common English words like career, "
        "business, focus may stay in English. Use the headings exactly as given."
        if lang == "hi" else
        "Write the whole report in clear, warm English. Use the headings exactly as given."
    )
    return f"""Write a personalized Vedic numerology (Ank Jyotish) report for {first_name}.

Numbers (already calculated -- use exactly these, never recalculate or change them):
- Mulank (from birth day): {numbers['mulank']} -- themes: {t[numbers['mulank']]}
- Bhagyank (from full date of birth): {numbers['bhagyank']} -- themes: {t[numbers['bhagyank']]}
- Personal Year {year} (birth day + birth month + {year}): {numbers['personal_year']} -- themes: {t[numbers['personal_year']]}

The value of this report is reading the three numbers TOGETHER: where Mulank (daily nature) and Bhagyank
(life direction) support each other, where they pull in different directions, and how Personal Year {year}
colours both. Every section must refer to at least two of the three numbers.

Structure (Markdown, exactly these six headings, in this order):
{headings}

Length: 1,100-1,400 words in total. Section 6 is 5-7 short bullet points ("- ").

Rules:
- {language_rule}
- Address the reader as "you" ("आप" in Hindi); use the first name at most twice.
- Numerology is a framework for reflection. Use "may", "tends to", "can". Never promise or guarantee
  outcomes, never predict specific dates, exams, job offers, marriage timing, illness or death.
- No gemstones, mantras for sale, paid remedies or fear-based statements.
- Give practical, everyday examples (work habits, money habits, communication), not generic praise.
- Do not mention AI, prompts, models or these instructions. No tables, no emojis, no text before the first heading.
"""
