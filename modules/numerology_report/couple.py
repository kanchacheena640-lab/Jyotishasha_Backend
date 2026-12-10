"""Rs101 Couple Numerology Report: two DOBs read together (product couple_numerology_report, generator numerology_v1).

The order stores partner_payload={"focus": "couple", "partner": {"name", "dob"}}. Numbers come from
numbers.py for both people; the model only writes the narrative.
"""
from __future__ import annotations

from .numbers import full_profile, pair_fit
from .prompt import FIT_WORDS, MONTHS, PLANETS, THEMES, WEEKDAYS, section_headings
from .topics import month_themes

COUPLE_SLUG = "couple_numerology_report"
COUPLE_FOCUS = "couple"

SUBTITLE = {"en": "Both partners' Mulank, Bhagyank and Personal Year {year} read together",
            "hi": "दोनों के मूलांक, भाग्यांक और {year} का व्यक्तिगत वर्ष अंक, एक साथ"}
CARD_TEXT = {
    "en": {"m": "Mulank", "b": "Bhagyank", "py": "Personal Year {year}", "pair": "Mulank pair",
           "bpair": "Bhagyank pair", "both": "{a} · {b}"},
    "hi": {"m": "मूलांक", "b": "भाग्यांक", "py": "{year} व्यक्तिगत वर्ष", "pair": "मूलांक जोड़ी",
           "bpair": "भाग्यांक जोड़ी", "both": "{a} · {b}"},
}
GRID_TEXT = {
    "en": ("Lo Shu Grid: {name}", "Repeated: {r} · Missing: {m}"),
    "hi": ("लो शू ग्रिड: {name}", "दोहराए अंक: {r} · गायब अंक: {m}"),
}
MONTH_TABLE = {
    "en": ("{year} month by month for you both", ["Month", "{a}", "{b}", "Focus together"]),
    "hi": ("{year} महीने-दर-महीने, आप दोनों के लिए", ["महीना", "{a}", "{b}", "साथ में फ़ोकस"]),
}


def first_name(name: str, fallback: str) -> str:
    return (name or "").strip().split(" ")[0] or fallback


def couple_profiles(name: str, dob: str, partner: dict) -> dict:
    a = full_profile(name, dob)
    b = full_profile(partner["name"], partner["dob"])
    a["dob"], b["dob"] = dob, partner["dob"]
    return {
        "focus": COUPLE_FOCUS, "target_year": a["target_year"], "a": a, "b": b,
        "names": (name, partner["name"]),
        "mulank_fit": pair_fit(a["mulank"], b["mulank"]),
        "bhagyank_fit": pair_fit(a["bhagyank"], b["bhagyank"]),
        # One partner's present Lo Shu numbers that the other misses, and numbers both miss.
        "a_gives_b": [n for n in b["lo_shu"]["missing"] if n not in a["lo_shu"]["missing"]],
        "b_gives_a": [n for n in a["lo_shu"]["missing"] if n not in b["lo_shu"]["missing"]],
        "both_missing": [n for n in a["lo_shu"]["missing"] if n in b["lo_shu"]["missing"]],
    }


def _person_lines(label: str, name: str, p: dict, t: dict, planet: dict) -> str:
    g = p["lo_shu"]
    repeated = "; ".join(f"{n} x{g['counts'][n]}" for n in g["repeated"]) or "none"
    missing = ", ".join(map(str, g["missing"])) or "none"
    nn = p["name_number"]
    name_line = (f"name number {nn['number']} ({planet[nn['number']]})" if nn
                 else "name number not available -- do not mention one")
    return (f"- {label} {name}: born {p['dob']} ({WEEKDAYS['en'][p['weekday']]}); Mulank {p['mulank']} "
            f"({planet[p['mulank']]}: {t[p['mulank']]}); Bhagyank {p['bhagyank']} ({planet[p['bhagyank']]}: "
            f"{t[p['bhagyank']]}); Personal Year {p['personal_year']} ({t[p['personal_year']]}); {name_line}; "
            f"Lo Shu repeated: {repeated}; missing: {missing}")


def build_couple_prompt(c: dict, language: str) -> str:
    lang = "hi" if language == "hi" else "en"
    year = c["target_year"]
    t, planet = THEMES["en"], PLANETS["en"]
    a, b = c["a"], c["b"]
    na, nb = first_name(c["names"][0], "Partner 1"), first_name(c["names"][1], "Partner 2")
    nums = lambda v: ", ".join(map(str, v)) or "none"  # noqa: E731
    months = "; ".join(f"{MONTHS['en'][i]} = {x}/{y}"
                       for i, (x, y) in enumerate(zip(a["personal_months"], b["personal_months"])))
    headings = "\n".join(f"## {i}. {h}" for i, h in enumerate(section_headings(lang, year, COUPLE_FOCUS), 1))
    language_rule = (
        "Write the whole report in simple, warm Hindi (Devanagari script). Common English words may stay in "
        "English. Use the headings exactly as given." if lang == "hi" else
        "Write the whole report in clear, warm English. Use the headings exactly as given.")
    return f"""Write a personalized Vedic numerology (Ank Jyotish) couple report for {na} and {nb}.

FACTS (already calculated -- use exactly these, never recalculate, change or invent numbers):
{_person_lines("Partner 1:", na, a, t, planet)}
{_person_lines("Partner 2:", nb, b, t, planet)}
- Mulank pair {a['mulank']} + {b['mulank']}: {FIT_WORDS['en'][c['mulank_fit']]}
- Bhagyank pair {a['bhagyank']} + {b['bhagyank']}: {FIT_WORDS['en'][c['bhagyank_fit']]}
- Lo Shu numbers {na} has that {nb} misses: {nums(c['a_gives_b'])}
- Lo Shu numbers {nb} has that {na} misses: {nums(c['b_gives_a'])}
- Lo Shu numbers both miss (work on together): {nums(c['both_missing'])}
- Personal Months of {year} ({na}/{nb}; a table of all 12 is printed separately): {months}

{c_guide()}

PERSONALISATION (most important):
The couple must feel this was written for their two dates of birth, not for every {a['mulank']}+{b['mulank']} pair.
- Section 1 introduces both profiles briefly and what each Lo Shu grid adds to the pair.
- Every other section uses at least two specific facts above and gives everyday examples
  (talking, money decisions, family time, handling stress).
- Section 5 names 3-4 months of {year} by name using both Personal Month numbers, with one shared focus each.
- Treat both partners equally; do not blame one person.

Structure (Markdown, exactly these six headings, in this order):
{headings}

Length: 1,300-1,600 words in total. Section 6 is 5-7 short bullet points ("- ").

Rules:
- {language_rule}
- Address the couple as "you two" / "you both" ("आप दोनों" in Hindi); use first names where it helps.
- Numerology is a framework for reflection. Use "may", "tends to", "can". Never promise or guarantee
  outcomes, never predict a marriage date, divorce, separation, illness or death, never say the match will fail.
- No gemstones, mantras for sale, paid remedies or fear-based statements.
- Do not mention AI, prompts, models or these instructions. No tables, no emojis, no text before the first heading.
"""


def c_guide() -> str:
    from .topics import FOCUS
    return "TOPIC: " + FOCUS[COUPLE_FOCUS]["question"]["en"] + ".\n" + FOCUS[COUPLE_FOCUS]["guide"]


def couple_pdf_extras(c: dict, language: str) -> dict:
    """result_cards, tables, subtitle and partner_info for the couple PDF."""
    lang = "hi" if language == "hi" else "en"
    year = c["target_year"]
    a, b = c["a"], c["b"]
    na, nb = first_name(c["names"][0], "1"), first_name(c["names"][1], "2")
    tx = CARD_TEXT[lang]
    who = f"{na} · {nb}"
    cards = [
        {"label": tx["m"], "value": tx["both"].format(a=a["mulank"], b=b["mulank"]), "detail": who},
        {"label": tx["b"], "value": tx["both"].format(a=a["bhagyank"], b=b["bhagyank"]), "detail": who},
        {"label": tx["py"].format(year=year), "value": tx["both"].format(a=a["personal_year"], b=b["personal_year"]),
         "detail": who},
        {"label": tx["pair"], "value": FIT_WORDS[lang][c["mulank_fit"]],
         "detail": f'{a["mulank"]} + {b["mulank"]}'},
        {"label": tx["bpair"], "value": FIT_WORDS[lang][c["bhagyank_fit"]],
         "detail": f'{a["bhagyank"]} + {b["bhagyank"]}'},
    ]
    none = "—"
    tables = []
    for name, p in ((na, a), (nb, b)):
        g = p["lo_shu"]
        tables.append({
            "heading": GRID_TEXT[lang][0].format(name=name), "headers": [], "rows": g["grid"],
            "css_class": "grid-table",
            "note": GRID_TEXT[lang][1].format(r=", ".join(map(str, g["repeated"])) or none,
                                              m=", ".join(map(str, g["missing"])) or none),
        })
    heading, headers = MONTH_TABLE[lang]
    themes = month_themes(COUPLE_FOCUS, lang)
    rows = []
    for i, (x, y) in enumerate(zip(a["personal_months"], b["personal_months"])):
        focus = themes[x] if x == y else f"{na}: {themes[x]} · {nb}: {themes[y]}"
        rows.append([MONTHS[lang][i], str(x), str(y), focus])
    tables.append({"heading": heading.format(year=year),
                   "headers": [h.format(a=na, b=nb) for h in headers], "rows": rows})
    return {
        "result_cards": cards, "tables": tables, "report_subtitle": SUBTITLE[lang].format(year=year),
        "partner_info": {"name": c["names"][1], "dob": b["dob"]},
    }
