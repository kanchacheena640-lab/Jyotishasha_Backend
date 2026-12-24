"""Dasha phase report PDF (English / Hindi) from dasha_phase.evidence. Deterministic."""
from __future__ import annotations

import os
from datetime import date

from jinja2 import Environment, FileSystemLoader, select_autoescape

from modules.dasha_phase.texts import AREA_NAMES, AREAS, HOUSES, LEVEL_NAMES, PLANETS, QUALITY
from modules.payments.baby_kundali_evidence import NAKSHATRAS, NAKSHATRAS_HI, PLANETS_HI, SIGNS, SIGNS_HI
from modules.payments.delivery_date_pdf import BASE_DIR, MONTHS_HI, ORD_HI, SITE

ORD_EN = {1: "1st", 2: "2nd", 3: "3rd"}

T = {
    "en": {
        "title": "Your {maha} - {antar} Phase",
        "subtitle": "A personal report on this Mahadasha and Antardasha, from your own birth chart",
        "person": "Your details", "name": "Name", "dob": "Date of birth", "tob": "Time of birth",
        "pob": "Place of birth", "lagna": "Ascendant", "rashi": "Moon sign", "nak": "Birth star",
        "phase": "{maha} Mahadasha, {antar} Antardasha", "dates": "{a} to {b}",
        "left": "{n} days left", "starts": "Starts in {n} days",
        "glance": "The phase in one minute", "areas": "Five parts of life",
        "why": "Why this phase is yours", "in_chart": "What your chart shows",
        "rules_sits": "{p} rules your {r} house and sits in your {h} house, in {s}.",
        "rules_sits_n": "{p} rules your {r} houses and sits in your {h} house, in {s}.",
        "node_sits": "{p} sits in your {h} house, in {s}. It gives results through {l}, the ruler of that sign.",
        "exalted": "It is strong in this sign.", "weak": "It is not at ease in this sign, so results need more effort.",
        "with": "With it: {p}.", "and": "and",
        "maha_line": "The larger period belongs to {p}, from your {h} house: {t}.",
        "area_lord": "Your {h} house ruler {p} is in the {at} house.",
        "sits": "{p} sits in your {h} house, so this part of life is directly active.",
        "rules": "{p} rules your {h} house, so this part of life is directly active.",
        "aspects": "{p} looks at your {h} house, so this part of life gets its attention.",
        "do": "Do", "care": "Take care",
        "steps": "Step by step, month by month",
        "steps_note": "Every antardasha has nine smaller periods. Each brings one part of your life forward. Good days: both the Moon and your birth star support you. Lighter days: keep big decisions and purchases for another day.",
        "step": "{p}: {t}", "month": "Month", "now": "now",
        "good": "Good days", "careful": "Lighter days", "none": "None",
        "slow": "Jupiter and Saturn from your Moon sign",
        "slow_line": "{p} in {s}, your {h} from the Moon", "since": "from {d}",
        "slow_good": "supports you", "slow_mid": "asks for steady effort",
        "remedy": "Simple remedies for this phase", "mantra": "Mantra", "day": "Day", "give": "Give",
        "mantra_l": "{m}, 108 times", "give_l": "{g}, on {d}, as much as you comfortably can",
        "habit": "Habit", "remedy_note": "No costly puja or gemstone is needed for this phase.",
        "next": "What comes next",
        "next_line": "On {d} your {maha} Mahadasha, {antar} Antardasha begins. It brings forward {t}.",
        "how": "How this report was made",
        "how_l": "Dates come from the Vimshottari dasha of your birth star. Houses are counted from your ascendant. Good and lighter days use Tara bal and Chandra bal. Birth time matters: an error of a few minutes can move the dates by some days.",
        "disc": "This report is guidance from Vedic astrology, not a guarantee. For health, legal and money decisions, please also ask a qualified expert.",
        "sample": "SAMPLE REPORT", "page": "Page",
    },
    "hi": {
        "title": "आपका {maha} - {antar} दौर",
        "subtitle": "इस महादशा और अंतर्दशा की व्यक्तिगत रिपोर्ट, आपकी अपनी जन्म कुंडली से",
        "person": "आपका विवरण", "name": "नाम", "dob": "जन्म तिथि", "tob": "जन्म समय",
        "pob": "जन्म स्थान", "lagna": "लग्न", "rashi": "चंद्र राशि", "nak": "जन्म नक्षत्र",
        "phase": "{maha} महादशा, {antar} अंतर्दशा", "dates": "{a} से {b}",
        "left": "{n} दिन बाकी", "starts": "{n} दिन में शुरू",
        "glance": "एक मिनट में पूरा दौर", "areas": "जीवन के पाँच हिस्से",
        "why": "यह दौर आपका क्यों है", "in_chart": "आपकी कुंडली में क्या दिखा",
        "rules_sits": "{p} आपके {r} भाव के स्वामी हैं और {h} भाव में, {s} राशि में बैठे हैं।",
        "rules_sits_n": "{p} आपके {r} भाव के स्वामी हैं और {h} भाव में, {s} राशि में बैठे हैं।",
        "node_sits": "{p} आपके {h} भाव में, {s} राशि में हैं। ये उस राशि के स्वामी {l} के ज़रिए फल देते हैं।",
        "exalted": "इस राशि में ये मज़बूत हैं।", "weak": "इस राशि में ये सहज नहीं हैं, इसलिए फल के लिए मेहनत ज़्यादा लगेगी।",
        "with": "साथ में: {p}।", "and": "और",
        "maha_line": "बड़ा दौर {p} का है, आपके {h} भाव से: {t}।",
        "area_lord": "आपके {h} भाव के स्वामी {p} {at} भाव में हैं।",
        "sits": "{p} आपके {h} भाव में हैं, इसलिए जीवन का यह हिस्सा सीधे सक्रिय है।",
        "rules": "{p} आपके {h} भाव के स्वामी हैं, इसलिए जीवन का यह हिस्सा सीधे सक्रिय है।",
        "aspects": "{p} की दृष्टि आपके {h} भाव पर है, इसलिए जीवन के इस हिस्से पर ध्यान रहेगा।",
        "do": "क्या करें", "care": "ध्यान रखें",
        "steps": "पड़ाव दर पड़ाव, महीने दर महीने",
        "steps_note": "हर अंतर्दशा में नौ छोटे दौर होते हैं। हर पड़ाव जीवन का एक हिस्सा आगे लाता है। अच्छे दिन: चंद्रमा और आपका जन्म नक्षत्र, दोनों साथ देते हैं। हल्के दिन: बड़े फ़ैसले और ख़रीदारी किसी और दिन रखें।",
        "step": "{p}: {t}", "month": "महीना", "now": "अभी",
        "good": "अच्छे दिन", "careful": "हल्के दिन", "none": "कोई नहीं",
        "slow": "आपकी चंद्र राशि से गुरु और शनि",
        "slow_line": "{p} {s} में, आपकी राशि से {h} स्थान पर", "since": "{d} से",
        "slow_good": "साथ देते हैं", "slow_mid": "लगातार मेहनत माँगते हैं",
        "remedy": "इस दौर के सरल उपाय", "mantra": "मंत्र", "day": "दिन", "give": "दान",
        "mantra_l": "{m}, 108 बार", "give_l": "{g}, {d} को, जितना सहज हो",
        "habit": "आदत", "remedy_note": "इस दौर के लिए महँगी पूजा या रत्न की ज़रूरत नहीं है।",
        "next": "इसके बाद क्या",
        "next_line": "{d} को आपकी {maha} महादशा, {antar} अंतर्दशा शुरू होगी। वह आगे लाएगी: {t}।",
        "how": "यह रिपोर्ट कैसे बनी",
        "how_l": "तारीखें आपके जन्म नक्षत्र की विंशोत्तरी दशा से हैं। भाव आपके लग्न से गिने गए हैं। अच्छे और हल्के दिन तारा बल और चंद्र बल से हैं। जन्म समय ज़रूरी है: कुछ मिनट के फ़र्क से तारीखें कुछ दिन आगे-पीछे हो सकती हैं।",
        "disc": "यह रिपोर्ट वैदिक ज्योतिष पर आधारित मार्गदर्शन है, गारंटी नहीं। सेहत, कानून और पैसे के फ़ैसलों में योग्य विशेषज्ञ से भी सलाह लें।",
        "sample": "सैंपल रिपोर्ट", "page": "पेज",
    },
}


def dmy(d: date) -> str:
    return d.strftime("%d-%m-%Y")


class _Words:
    """Names and sentences in one language."""

    def __init__(self, lang: str):
        self.hi = lang == "hi"
        self.t = T["hi" if self.hi else "en"]

    def pick(self, pair):
        return pair[1] if self.hi else pair[0]

    def planet(self, p):
        return PLANETS_HI[p] if self.hi else p

    def sign(self, i):
        return SIGNS_HI[i] if self.hi else SIGNS[i]

    def nak(self, i):
        return NAKSHATRAS_HI[i] if self.hi else NAKSHATRAS[i]

    def ord(self, n):
        return ORD_HI[n] if self.hi else ORD_EN.get(n, f"{n}th")

    def short(self, house):
        return HOUSES[house][1 if self.hi else 0]

    def on(self, house):
        return HOUSES[house][3 if self.hi else 2]

    def join(self, items):
        items = list(items)
        if len(items) < 2:
            return "".join(items)
        return f"{', '.join(items[:-1])} {self.t['and']} {items[-1]}"

    def days(self, runs):
        """[(1st, 3rd), (9th, 9th)] -> '1-3, 9'"""
        return ", ".join(str(a.day) if a == b else f"{a.day}-{b.day}" for a, b in runs) or self.t["none"]


def _placement(w: _Words, v: dict) -> str:
    t, name = w.t, w.planet(v["planet"])
    if v["rules"]:
        line = t["rules_sits" if len(v["rules"]) == 1 else "rules_sits_n"].format(
            p=name, r=w.join(w.ord(h) for h in v["rules"]), h=w.ord(v["house"]), s=w.sign(v["sign"]))
    else:
        line = t["node_sits"].format(p=name, h=w.ord(v["house"]), s=w.sign(v["sign"]), l=w.planet(v["sign_lord"]))
    if v["dignity"]:
        line += " " + t["exalted" if v["dignity"] > 0 else "weak"]
    if v["with"]:
        line += " " + t["with"].format(p=w.join(w.planet(p) for p in v["with"]))
    return line


def _area(w: _Words, ev: dict, a: dict) -> dict:
    t, antar = w.t, ev["antar"]
    meaning, todo = AREAS[a["key"]][a["level"]]
    why = [t["area_lord"].format(h=w.ord(a["house"]), p=w.planet(a["lord"]), at=w.ord(a["lord_house"]))]
    if a["lord"] == antar:  # the phase planet itself: the "rules" line says it
        why = []
    if a["touch"]:
        why.append(t[a["touch"]].format(p=w.planet(antar), h=w.ord(a["touched"])))
    return {"name": w.pick(AREA_NAMES[a["key"]]), "level": a["level"], "level_name": w.pick(LEVEL_NAMES[a["level"]]),
            "meaning": w.pick(meaning), "planet": w.pick(PLANETS[antar][a["key"]]), "todo": w.pick(todo), "why": why}


def _step(w: _Words, ev: dict, x: dict) -> dict:
    t, text = w.t, PLANETS[x["lord"]]
    month = lambda d: f"{MONTHS_HI[d.month - 1] if w.hi else d.strftime('%B')} {d.year}"
    # The opening step has the phase planet itself, already described on the first page.
    lines = [] if x["lord"] == ev["antar"] else [w.pick(text[k]) for k in ("feel", "work", "money", "love")]
    return {
        "title": t["step"].format(p=w.planet(x["lord"]), t=w.short(x["house"])),
        "dates": t["dates"].format(a=dmy(x["start"]), b=dmy(x["end"])),
        "level": x["level"], "level_name": w.pick(LEVEL_NAMES[x["level"]]),
        "lines": [w.on(x["house"]), *lines], "do": w.pick(text["do"]),
        "months": [{"name": month(m["from"]), "good": w.days(m["good"]), "care": w.days(m["care"])} for m in x["months"]],
    }


def build_context(ev: dict, person: dict, lang: str, is_sample: bool = False) -> dict:
    w = _Words(lang)
    t, antar, maha = w.t, ev["antar"], ev["maha"]
    names = {"maha": w.planet(maha), "antar": w.planet(antar)}
    text = PLANETS[antar]
    q = QUALITY[ev["quality"]]
    houses = list(dict.fromkeys([ev["antar_view"]["house"], *ev["antar_view"]["rules"]]))
    count = (ev["start"] - ev["on"]).days if ev["upcoming"] else (ev["end"] - ev["on"]).days
    slow = [
        {"line": t["slow_line"].format(p=w.planet(p), s=w.sign(x["sign"]), h=w.ord(x["house"])),
         "since": t["now"] if x["from"] <= ev["on"] else t["since"].format(d=dmy(x["from"])), "good": x["good"], "tag": t["slow_good" if x["good"] else "slow_mid"]}
        for p, rows in ev["slow"].items() for x in rows
    ]
    return {
        "t": t, "lang": lang, "is_sample": is_sample, "fonts": os.path.join(BASE_DIR, "fonts"), "site": SITE,
        "title": t["title"].format(**names),
        "person": {**person, "dob": dmy(date.fromisoformat(str(person["dob"])[:10])), "lagna": w.sign(ev["lagna"]),
                   "rashi": w.sign(ev["moon"]["sign"]), "nak": w.nak(ev["moon"]["nakshatra"])},
        "phase": t["phase"].format(**names), "dates": t["dates"].format(a=dmy(ev["start"]), b=dmy(ev["end"])),
        "count": t["starts" if ev["upcoming"] else "left"].format(n=count),
        "quality": ev["quality"], "quality_name": w.pick(q[:2]), "quality_text": w.pick(q[2:]),
        "feel": w.pick(text["feel"]), "do": w.pick(text["do"]), "care": w.pick(text["care"]),
        "themes": [w.on(h) for h in houses],
        "placement": _placement(w, ev["antar_view"]),
        "maha_line": None if maha == antar else t["maha_line"].format(
            p=w.planet(maha), h=w.ord(ev["maha_view"]["house"]), t=w.short(ev["maha_view"]["house"])),
        "areas": [_area(w, ev, a) for a in ev["areas"]],
        "steps": [_step(w, ev, x) for x in ev["steps"]],
        "slow": slow,
        "remedy": [(t["mantra"], t["mantra_l"].format(m=w.pick(text["mantra"]))), (t["day"], w.pick(text["day"])),
                   (t["give"], t["give_l"].format(g=w.pick(text["give"]), d=w.pick(text["day"]))),
                   (t["habit"], w.pick(text["do"]))],
        "next": ev["next"] and t["next_line"].format(
            d=dmy(ev["next"]["start"]), maha=w.planet(ev["next"]["maha"]), antar=w.planet(ev["next"]["antar"]),
            t=w.short(ev["next"]["house"])),
    }


def render_dasha_phase_pdf(ev: dict, person: dict, lang: str, output_path: str, is_sample: bool = False) -> str:
    from weasyprint import HTML
    env = Environment(loader=FileSystemLoader(os.path.join(BASE_DIR, "templates")),
                      autoescape=select_autoescape(["html"]))
    html = env.get_template("dasha_phase_report.html").render(
        **build_context(ev, person, "hi" if lang == "hi" else "en", is_sample))
    HTML(string=html, base_url=BASE_DIR).write_pdf(output_path)
    return output_path
