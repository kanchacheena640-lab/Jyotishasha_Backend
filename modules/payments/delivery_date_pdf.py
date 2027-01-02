"""PDF for the Best Baby Delivery Date & Time report (deterministic, EN/HI). Reads delivery_date_evidence."""
from __future__ import annotations

import calendar
import os
from collections import OrderedDict
from datetime import date

from jinja2 import Environment, FileSystemLoader, select_autoescape

from modules.payments.delivery_date_evidence import (
    CHANDRA_GOOD, TARA_GOOD, nak_name, naamakshar, planet_name, sign_name, tara_name, weekday_name,
)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SITE = "https://www.jyotishasha.com"

MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
ORD_HI = {1: "पहले", 2: "दूसरे", 3: "तीसरे", 4: "चौथे", 5: "पाँचवें", 6: "छठे", 7: "सातवें", 8: "आठवें",
          9: "नौवें", 10: "दसवें", 11: "ग्यारहवें", 12: "बारहवें"}
SLOT_HI = {"Amrit": "अमृत", "Shubh": "शुभ", "Labh": "लाभ", "Abhijit": "अभिजित"}
MAHAPURUSH = {"ruchaka": ("Ruchaka", "रुचक"), "bhadra": ("Bhadra", "भद्र"), "hamsa": ("Hamsa", "हंस"),
              "malavya": ("Malavya", "मालव्य"), "shasha": ("Shasha", "शश")}
WEEK_HEAD = {"en": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
             "hi": ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"]}

T = {
    "en": {
        "title": "Best Baby Delivery Date & Time Report",
        "subtitle": "Personalised from the mother's Kundali",
        "mother": "Mother's details", "name": "Name", "dob": "Date of birth", "tob": "Time of birth",
        "pob": "Place of birth", "janm_nak": "Janm nakshatra", "rashi": "Moon sign (Rashi)", "pada": "pada",
        "window": "Dates checked", "summary": "{b} best dates, {o} okay dates, {a} dates to avoid",
        "how": "How these dates were chosen",
        "how1": "<b>Child-birth muhurat:</b> tithi, weekday, nakshatra, yoga and karana, the same rules as the jyotishasha.com child-birth muhurat pages.",
        "how2": "<b>Mother's Kundali:</b> Tara bal (the day's nakshatra counted from her janm nakshatra) and Chandra bal (the Moon's house from her Moon sign).",
        "how3": "<b>For the baby:</b> no Gand Mool nakshatra, no Rahu Kaal, Gulika, Yamaganda or Bhadra, and a strong lagna at that time.",
        "top": "Top 5 dates for you", "date": "Date", "day": "Day", "time": "Best time", "lagna": "Baby's lagna",
        "akshar": "Name letter", "okay_tag": "okay", "best_tag": "best",
        "detail": "Your top dates in detail",
        "why": "Why this date", "site_match": "Matches the child-birth muhurat: {t} tithi, {n} nakshatra, {w}",
        "tara": "Mother's Tara bal: {t} ({q})", "chandra": "Moon {h} from the mother's Moon sign ({q})",
        "good": "favourable", "neutral": "neutral",
        "windows": "Best time windows", "slot": "{s} Chaughadiya",
        "baby": "Baby at this time", "baby_line": "Lagna {l} · Rashi {r} · {n} nakshatra, pada {p} · Name letter <b>{a}</b>",
        "lord": "Lagna lord {p} in the {h} house (strong)", "jup": "Jupiter in the {h} house (blessing)",
        "gaja": "Gajakesari Yog in the baby's chart",
        "month": "Delivery month you chose", "near": "nearest",
        "near_note": "{m} has {n} dates that fit the mother's Kundali. The dates marked \"nearest\" are the closest good dates outside that month.",
        "raj": "Rajyog", "raj_yes": "Yes",
        "raj_line": "Rajyog in the baby's chart at this time",
        "raj_kt": "{a} and {b} (lords of a kendra and a trikona) are linked", "raj_yk": "{a} rules both a kendra and a trikona and is well placed",
        "raj_mp": "{y} Yog ({a} strong in a kendra)",
        "how4": "<b>Rajyog:</b> the baby's chart at each time is checked for a link between kendra and trikona lords, a well-placed yogakaraka planet, and the five Panch Mahapurush yogas. A date without a rajyog in this list is also an auspicious date.",
        "cal": "90-day calendar", "leg_best": "Best", "leg_ok": "Okay", "leg_avoid": "Avoid",
        "cal_note": "Time in a green or yellow box is the best time window of that day.",
        "all": "All good dates with time", "status": "Type",
        "avoid": "Dates to avoid and why",
        "r_gand": "Gand Mool nakshatra for the baby", "r_tara": "Vipat / Pratyari / Vadha tara for the mother",
        "r_chandra": "Moon 4th / 8th / 12th from the mother's Moon sign", "r_tithi": "Inauspicious tithi",
        "r_nak": "Inauspicious nakshatra", "r_lagna": "No strong lagna in a clean time window",
        "if_other": "If the delivery happens at another time",
        "if1": "Your doctor's advice always comes first. A safe delivery for mother and baby is the most important thing; the muhurat only helps you choose within the dates your doctor allows.",
        "if2": "If the baby is born in a Gand Mool nakshatra, a simple Gand Mool shanti puja is done when the Moon returns to the same nakshatra (about 27 days later). There is no need to worry.",
        "if3": "Every child's Kundali has its own strengths. The exact chart is made from the real birth time.",
        "after": "After the baby is born",
        "after1": "Get your baby's complete Janam Kundali (nakshatra, name letters, doshas, sanskar dates) for ₹499:",
        "after2": "Naamkaran and other sanskar muhurat for free:",
        "times_note": "All times are in IST for {c}. In another city the times can shift by a few minutes.",
        "disclaimer": "This report is based on Vedic astrology for guidance only. It is not medical advice. Always follow your doctor's decision on the date and method of delivery.",
        "sample": "SAMPLE REPORT", "page": "Page",
    },
    "hi": {
        "title": "बच्चे की डिलीवरी की शुभ तारीख और समय रिपोर्ट",
        "subtitle": "माँ की कुंडली के अनुसार व्यक्तिगत रिपोर्ट",
        "mother": "माँ का विवरण", "name": "नाम", "dob": "जन्म तिथि", "tob": "जन्म समय", "pob": "जन्म स्थान",
        "janm_nak": "जन्म नक्षत्र", "rashi": "चंद्र राशि", "pada": "चरण",
        "window": "जाँची गई तारीखें", "summary": "{b} सबसे शुभ, {o} ठीक, {a} टालने वाली तारीखें",
        "how": "ये तारीखें कैसे चुनी गईं",
        "how1": "<b>शिशु जन्म मुहूर्त:</b> तिथि, वार, नक्षत्र, योग और करण, वही नियम जो jyotishasha.com के शिशु जन्म मुहूर्त पेज पर हैं।",
        "how2": "<b>माँ की कुंडली:</b> तारा बल (माँ के जन्म नक्षत्र से उस दिन का नक्षत्र) और चंद्र बल (माँ की राशि से चंद्रमा का भाव)।",
        "how3": "<b>बच्चे के लिए:</b> गंडमूल नक्षत्र नहीं, राहु काल, गुलिक, यमगंड और भद्रा नहीं, और उस समय मजबूत लग्न।",
        "top": "आपके लिए टॉप 5 तारीखें", "date": "तारीख", "day": "वार", "time": "सबसे अच्छा समय",
        "lagna": "बच्चे का लग्न", "akshar": "नाम अक्षर", "okay_tag": "ठीक", "best_tag": "शुभ",
        "detail": "टॉप तारीखें विस्तार से",
        "why": "यह तारीख क्यों", "site_match": "शिशु जन्म मुहूर्त से मेल: {t} तिथि, {n} नक्षत्र, {w}",
        "tara": "माँ का तारा बल: {t} ({q})", "chandra": "चंद्रमा माँ की राशि से {h} भाव में ({q})",
        "good": "शुभ", "neutral": "सामान्य",
        "windows": "सबसे अच्छे समय", "slot": "{s} चौघड़िया",
        "baby": "इस समय जन्म हो तो बच्चे की कुंडली", "baby_line": "लग्न {l} · राशि {r} · {n} नक्षत्र, चरण {p} · नाम अक्षर <b>{a}</b>",
        "lord": "लग्नेश {p} {h} भाव में (मजबूत)", "jup": "गुरु {h} भाव में (आशीर्वाद)",
        "gaja": "बच्चे की कुंडली में गजकेसरी योग",
        "month": "आपका चुना हुआ महीना", "near": "सबसे पास",
        "near_note": "{m} में माँ की कुंडली से मिलने वाली {n} तारीखें हैं। \"सबसे पास\" लिखी तारीखें उस महीने के बाहर की सबसे नज़दीकी अच्छी तारीखें हैं।",
        "raj": "राजयोग", "raj_yes": "हाँ",
        "raj_line": "इस समय बच्चे की कुंडली में राजयोग",
        "raj_kt": "{a} और {b} (केंद्र और त्रिकोण के स्वामी) का संबंध", "raj_yk": "{a} केंद्र और त्रिकोण दोनों का स्वामी और अच्छे भाव में",
        "raj_mp": "{y} योग ({a} केंद्र में मजबूत)",
        "how4": "<b>राजयोग:</b> हर समय पर बच्चे की कुंडली में केंद्र और त्रिकोण के स्वामियों का संबंध, अच्छे भाव में बैठा योगकारक ग्रह और पंच महापुरुष योग देखे जाते हैं। इस सूची की जिस तारीख पर राजयोग नहीं है, वह भी शुभ तारीख है।",
        "cal": "90 दिन का कैलेंडर", "leg_best": "सबसे शुभ", "leg_ok": "ठीक", "leg_avoid": "टालें",
        "cal_note": "हरे या पीले खाने में लिखा समय उस दिन का सबसे अच्छा समय है।",
        "all": "सभी अच्छी तारीखें और समय", "status": "प्रकार",
        "avoid": "किन तारीखों से बचें और क्यों",
        "r_gand": "बच्चे के लिए गंडमूल नक्षत्र", "r_tara": "माँ के लिए विपत / प्रत्यरि / वध तारा",
        "r_chandra": "चंद्रमा माँ की राशि से 4, 8 या 12वें भाव में", "r_tithi": "अशुभ तिथि",
        "r_nak": "अशुभ नक्षत्र", "r_lagna": "साफ़ समय में मजबूत लग्न नहीं",
        "if_other": "अगर डिलीवरी किसी और समय हो जाए",
        "if1": "डॉक्टर की सलाह हमेशा सबसे पहले है। माँ और बच्चे की सुरक्षित डिलीवरी सबसे ज़रूरी है; मुहूर्त सिर्फ़ डॉक्टर की बताई तारीखों में से चुनने में मदद करता है।",
        "if2": "अगर बच्चे का जन्म गंडमूल नक्षत्र में हो, तो लगभग 27 दिन बाद जब चंद्रमा उसी नक्षत्र में लौटे, तब सरल गंडमूल शांति पूजा की जाती है। चिंता की कोई बात नहीं।",
        "if3": "हर बच्चे की कुंडली की अपनी ताकत होती है। सही कुंडली असली जन्म समय से ही बनती है।",
        "after": "बच्चे के जन्म के बाद",
        "after1": "बच्चे की संपूर्ण जन्म कुंडली (नक्षत्र, नाम अक्षर, दोष, संस्कार तारीखें) सिर्फ़ ₹499 में:",
        "after2": "नामकरण और दूसरे संस्कारों के मुहूर्त मुफ़्त:",
        "times_note": "सभी समय {c} के अनुसार IST में हैं। दूसरे शहर में समय कुछ मिनट आगे-पीछे हो सकता है।",
        "disclaimer": "यह रिपोर्ट वैदिक ज्योतिष पर आधारित मार्गदर्शन है, चिकित्सा सलाह नहीं। डिलीवरी की तारीख और तरीके पर हमेशा डॉक्टर का निर्णय मानें।",
        "sample": "सैंपल रिपोर्ट", "page": "पेज",
    },
}


def _d(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}-{m}-{y}"


def _ord(n: int, lang: str) -> str:
    if lang == "hi":
        return ORD_HI[n]
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def _tithi(name: str, lang: str) -> str:
    if lang != "hi":
        return name
    from services.muhurth_engine import TITHI_HI
    return TITHI_HI.get(name, name)


def _month_title(y: int, m: int, lang: str) -> str:
    return f"{MONTHS_HI[m - 1]} {y}" if lang == "hi" else f"{calendar.month_name[m]} {y}"


def _rajyog_text(y: dict, lang: str) -> str:
    t, names = T[lang], [planet_name(p, lang) for p in y["planets"]]
    if y["kind"] == "mahapurush":
        return t["raj_mp"].format(y=MAHAPURUSH[y["name"]][1 if lang == "hi" else 0], a=names[0])
    if y["kind"] == "yogakaraka":
        return t["raj_yk"].format(a=names[0])
    return t["raj_kt"].format(a=names[0], b=names[1])


def _window_view(w: dict, lang: str) -> dict:
    t = T[lang]
    why = []
    if w["lord_house"] in (1, 4, 5, 7, 9, 10):
        why.append(t["lord"].format(p=planet_name(w["lagna_lord"], lang), h=_ord(w["lord_house"], lang)))
    if w["jupiter_house"] in (1, 4, 5, 7, 9, 10) and w["lagna_lord"] != "Jupiter":
        why.append(t["jup"].format(h=_ord(w["jupiter_house"], lang)))
    if w["gajakesari"]:
        why.append(t["gaja"])
    return {
        "time": f"{w['start']} – {w['end']}",
        "slot": t["slot"].format(s=SLOT_HI.get(w["slot"], w["slot"]) if lang == "hi" else w["slot"]),
        "baby": t["baby_line"].format(l=sign_name(w["lagna"], lang), r=sign_name(w["moon_sign"], lang),
                                      n=nak_name(w["nak"], lang), p=w["pada"], a=naamakshar(w["nak"], w["pada"], lang)),
        "lagna": sign_name(w["lagna"], lang), "akshar": naamakshar(w["nak"], w["pada"], lang),
        "why": why, "rajyogas": [_rajyog_text(y, lang) for y in w["rajyogas"]],
        "tara": t["tara"].format(t=tara_name(w["tara"], lang), q=t["good"] if w["tara"] in TARA_GOOD else t["neutral"]),
        "chandra": t["chandra"].format(h=_ord(w["chandra"], lang), q=t["good"] if w["chandra"] in CHANDRA_GOOD else t["neutral"]),
    }


def _day_view(x: dict, lang: str) -> dict:
    t = T[lang]
    from services.muhurth_engine import NAKSHATRA_HI
    nak = NAKSHATRA_HI.get(x["nakshatra"], x["nakshatra"]) if lang == "hi" else x["nakshatra"]
    wins = [_window_view(w, lang) for w in x["windows"]]
    return {
        "date": _d(x["date"]), "weekday": weekday_name(x["weekday"], lang), "status": x["status"],
        "tag": t["best_tag"] if x["status"] == "best" else t["okay_tag"],
        "site": t["site_match"].format(t=_tithi(x["tithi"], lang), n=nak, w=weekday_name(x["weekday"], lang)),
        "windows": wins, "first": wins[0] if wins else None,
    }


def _avoid_reason(x: dict) -> str:
    if x["nak_bad"]:
        return "r_gand" if x["nakshatra"] in ("Ashwini", "Ashlesha", "Magha", "Jyeshtha", "Mula", "Revati") else "r_nak"
    if x["tithi_bad"]:
        return "r_tithi"
    rej = x["rejected"]
    if rej:
        key = max(rej, key=rej.get)
        return {"gand_mool": "r_gand", "tara_bad": "r_tara", "chandra_bad": "r_chandra"}[key]
    return "r_lagna"


def _calendar(ev: dict, lang: str) -> list:
    by_date = {x["date"]: x for x in ev["days"]}
    start, end = date.fromisoformat(ev["start"]), date.fromisoformat(ev["end"])
    months, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        weeks = []
        for wk in calendar.Calendar(firstweekday=6).monthdatescalendar(y, m):
            row = []
            for d in wk:
                x = by_date.get(d.isoformat()) if d.month == m else None
                row.append({"day": d.day if d.month == m else "", "status": x["status"] if x else "none",
                            "time": x["windows"][0]["start"] if x and x["windows"] and x["status"] != "avoid" else ""})
            weeks.append(row)
        months.append({"title": _month_title(y, m, lang), "weeks": weeks})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def build_context(ev: dict, mother: dict, lang: str, is_sample: bool = False) -> dict:
    lang = "hi" if lang == "hi" else "en"
    t = T[lang]
    good = [_day_view(x, lang) for x in ev["days"] if x["status"] in ("best", "ok")]
    avoid = OrderedDict((k, []) for k in ("r_gand", "r_tara", "r_chandra", "r_tithi", "r_nak", "r_lagna"))
    for x in ev["days"]:
        if x["status"] == "avoid":
            avoid[_avoid_reason(x)].append(_d(x["date"])[:5])
    mo = ev["mother"]
    month = ev.get("month")
    top = [{**_day_view(x, lang), "near": bool(month) and x["date"][:7] != month} for x in ev["top"]]
    month_title = _month_title(int(month[:4]), int(month[5:]), lang) if month else ""
    inside = sum(1 for d in top if not d["near"])
    loc = "/hi" if lang == "hi" else ""
    return {
        "t": t, "lang": lang, "is_sample": is_sample, "fonts": os.path.join(BASE_DIR, "fonts"),
        "mother": {**mother, "dob": _d(mother["dob"]), "nak": nak_name(mo["nakshatra"], lang), "pada": mo["pada"],
                   "rashi": sign_name(mo["moon_sign"], lang)},
        "window": f"{_d(ev['start'])} – {_d(ev['end'])}",
        "summary": t["summary"].format(b=ev["counts"]["best"], o=ev["counts"]["ok"], a=ev["counts"]["avoid"]),
        "top": top, "month_title": month_title,
        "near_note": t["near_note"].format(m=month_title, n=inside) if month and inside < len(top) else "",
        "good": good, "avoid": [(t[k], v) for k, v in avoid.items() if v],
        "months": _calendar(ev, lang), "week_head": WEEK_HEAD[lang],
        "baby_url": f"{SITE}/reports/baby_janam_kundali_report",
        "muhurat_url": f"{SITE}{loc}/panchang/muhurat/naamkaran-muhurat",
        "times_note": t["times_note"].format(c=mother.get("pob", "")),
    }


def render_delivery_date_pdf(ev: dict, mother: dict, lang: str, output_path: str, is_sample: bool = False) -> str:
    from weasyprint import HTML
    env = Environment(loader=FileSystemLoader(os.path.join(BASE_DIR, "templates")),
                      autoescape=select_autoescape(["html"]))
    html = env.get_template("delivery_date_report.html").render(**build_context(ev, mother, lang, is_sample))
    HTML(string=html, base_url=BASE_DIR).write_pdf(output_path)
    return output_path
