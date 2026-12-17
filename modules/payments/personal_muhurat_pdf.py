"""PDF for the personal purchase muhurat report (vehicle first). Deterministic, EN/HI."""
from __future__ import annotations

import os
from collections import OrderedDict

from jinja2 import Environment, FileSystemLoader, select_autoescape

from modules.payments.delivery_date_evidence import nak_name, sign_name, tara_name, weekday_name
from modules.payments.delivery_date_pdf import BASE_DIR, SITE, SLOT_HI, WEEK_HEAD, _calendar, _d, _ord, _tithi
from modules.payments.baby_kundali_evidence import CHANDRA_GOOD, TARA_GOOD

COMMON = {
    "en": {
        "person": "Your details", "name": "Name", "dob": "Date of birth", "tob": "Time of birth",
        "pob": "Place of birth", "janm_nak": "Janm nakshatra", "rashi": "Moon sign (Rashi)", "pada": "pada",
        "window": "Dates checked", "summary": "{b} best dates, {o} okay dates, {a} dates to avoid",
        "how": "How these dates were chosen", "top": "Top 5 dates for you", "date": "Date", "day": "Day",
        "time": "Best time", "tithi_nak": "Tithi · Nakshatra", "okay_tag": "okay", "best_tag": "best",
        "detail": "Your top dates in detail", "windows": "Best time windows", "slot": "{s} Chaughadiya",
        "tara": "Your Tara bal: {t} ({q})", "chandra": "Moon {h} from your Moon sign ({q})",
        "good": "favourable", "neutral": "neutral",
        "cal": "Calendar", "leg_best": "Best", "leg_ok": "Okay", "leg_avoid": "Avoid",
        "cal_note": "Time in a green or yellow box is the best time window of that day.",
        "all": "All good dates with time", "avoid": "Dates to avoid and why",
        "r_tara": "Vipat / Pratyari / Vadha tara for you", "r_chandra": "Moon 4th / 8th / 12th from your Moon sign",
        "r_tithi": "Inauspicious tithi", "r_nak": "Inauspicious nakshatra", "r_day": "Inauspicious weekday",
        "r_time": "No clean time window (Rahu Kaal, Gulika, Yamaganda or Bhadra)",
        "times_note": "All times are in IST for {c}. In another city the times can shift by a few minutes.",
        "sample": "SAMPLE REPORT", "page": "Page",
    },
    "hi": {
        "person": "आपका विवरण", "name": "नाम", "dob": "जन्म तिथि", "tob": "जन्म समय", "pob": "जन्म स्थान",
        "janm_nak": "जन्म नक्षत्र", "rashi": "चंद्र राशि", "pada": "चरण",
        "window": "जाँची गई तारीखें", "summary": "{b} सबसे शुभ, {o} ठीक, {a} टालने वाली तारीखें",
        "how": "ये तारीखें कैसे चुनी गईं", "top": "आपके लिए टॉप 5 तारीखें", "date": "तारीख", "day": "वार",
        "time": "सबसे अच्छा समय", "tithi_nak": "तिथि · नक्षत्र", "okay_tag": "ठीक", "best_tag": "शुभ",
        "detail": "टॉप तारीखें विस्तार से", "windows": "सबसे अच्छे समय", "slot": "{s} चौघड़िया",
        "tara": "आपका तारा बल: {t} ({q})", "chandra": "चंद्रमा आपकी राशि से {h} भाव में ({q})",
        "good": "शुभ", "neutral": "सामान्य",
        "cal": "कैलेंडर", "leg_best": "सबसे शुभ", "leg_ok": "ठीक", "leg_avoid": "टालें",
        "cal_note": "हरे या पीले खाने में लिखा समय उस दिन का सबसे अच्छा समय है।",
        "all": "सभी अच्छी तारीखें और समय", "avoid": "किन तारीखों से बचें और क्यों",
        "r_tara": "आपके लिए विपत / प्रत्यरि / वध तारा", "r_chandra": "चंद्रमा आपकी राशि से 4, 8 या 12वें भाव में",
        "r_tithi": "अशुभ तिथि", "r_nak": "अशुभ नक्षत्र", "r_day": "अशुभ वार",
        "r_time": "साफ़ समय नहीं (राहु काल, गुलिक, यमगंड या भद्रा)",
        "times_note": "सभी समय {c} के अनुसार IST में हैं। दूसरे शहर में समय कुछ मिनट आगे-पीछे हो सकता है।",
        "sample": "सैंपल रिपोर्ट", "page": "पेज",
    },
}

ACTIVITY_TEXT = {
    "vehicle": {
        "en": {
            "title": "Best Time to Buy a Vehicle as per Your Kundali",
            "subtitle": "Car, bike or scooty: personal dates from your own birth chart",
            "how1": "<b>Vehicle purchase muhurat:</b> tithi, weekday, nakshatra, yoga and karana, the same rules as the jyotishasha.com vehicle muhurat pages.",
            "how2": "<b>Your Kundali:</b> Tara bal (the day's nakshatra counted from your janm nakshatra) and Chandra bal (the Moon's house from your Moon sign).",
            "how3": "<b>The exact time:</b> only Amrit, Shubh, Labh Chaughadiya or Abhijit, with Rahu Kaal, Gulika, Yamaganda and Bhadra removed. A movable (chara) lagna, good for things that move, gets preference.",
            "lagna_good": "Movable lagna {l}: good for a vehicle", "lagna_other": "Lagna {l}",
            "tips": "On the day",
            "tip_list": [
                "Pay the booking amount or take the delivery inside the time window: that is the moment the muhurat counts from.",
                "Do a small puja before the first drive: a swastik with roli on the vehicle, coconut and a short prayer.",
                "If the dealer can only give another date, pick the nearest green or yellow date in the calendar and use its time.",
            ],
            "more": "More for you",
            "more1": "Vehicle, land and home yogas in your Kundali (Property Report, ₹99):",
            "more2": "Vehicle muhurat for the coming months (free):",
            "disclaimer": "This report is based on Vedic astrology for guidance only. Check the vehicle, papers, insurance and finance terms as usual.",
        },
        "hi": {
            "title": "कुंडली अनुसार वाहन खरीदने का शुभ समय",
            "subtitle": "कार, बाइक या स्कूटी: आपकी अपनी कुंडली से व्यक्तिगत तारीखें",
            "how1": "<b>वाहन खरीद मुहूर्त:</b> तिथि, वार, नक्षत्र, योग और करण, वही नियम जो jyotishasha.com के वाहन मुहूर्त पेज पर हैं।",
            "how2": "<b>आपकी कुंडली:</b> तारा बल (आपके जन्म नक्षत्र से उस दिन का नक्षत्र) और चंद्र बल (आपकी राशि से चंद्रमा का भाव)।",
            "how3": "<b>सही समय:</b> सिर्फ़ अमृत, शुभ, लाभ चौघड़िया या अभिजित, राहु काल, गुलिक, यमगंड और भद्रा हटाकर। चर लग्न (चलने वाली चीज़ों के लिए शुभ) को प्राथमिकता।",
            "lagna_good": "चर लग्न {l}: वाहन के लिए शुभ", "lagna_other": "लग्न {l}",
            "tips": "उस दिन क्या करें",
            "tip_list": [
                "बुकिंग की राशि या गाड़ी की डिलीवरी इसी समय में लें: मुहूर्त उसी क्षण से माना जाता है।",
                "पहली ड्राइव से पहले छोटी पूजा करें: गाड़ी पर रोली से स्वास्तिक, नारियल और छोटी प्रार्थना।",
                "अगर डीलर दूसरी तारीख ही दे सके, तो कैलेंडर में सबसे पास की हरी या पीली तारीख चुनें और उसका समय लें।",
            ],
            "more": "आपके लिए और",
            "more1": "आपकी कुंडली में वाहन, भूमि और घर के योग (प्रॉपर्टी रिपोर्ट, ₹99):",
            "more2": "आने वाले महीनों के वाहन मुहूर्त (मुफ़्त):",
            "disclaimer": "यह रिपोर्ट वैदिक ज्योतिष पर आधारित मार्गदर्शन है। गाड़ी, कागज़, बीमा और फाइनेंस की शर्तें हमेशा की तरह जाँच लें।",
        },
        "yog_slug": "property_report", "muhurat_path": "/panchang/muhurat/vehicle-muhurat",
    },
}


def _window_view(w: dict, lang: str, t: dict) -> dict:
    lagna = sign_name(w["lagna"], lang)
    return {
        "time": f"{w['start']} – {w['end']}",
        "slot": t["slot"].format(s=SLOT_HI.get(w["slot"], w["slot"]) if lang == "hi" else w["slot"]),
        "lagna_note": (t["lagna_good"] if w["lagna_ok"] else t["lagna_other"]).format(l=lagna),
        "tara": t["tara"].format(t=tara_name(w["tara"], lang), q=t["good"] if w["tara"] in TARA_GOOD else t["neutral"]),
        "chandra": t["chandra"].format(h=_ord(w["chandra"], lang), q=t["good"] if w["chandra"] in CHANDRA_GOOD else t["neutral"]),
    }


def _day_view(x: dict, lang: str, t: dict) -> dict:
    from services.muhurth_engine import NAKSHATRA_HI
    nak = NAKSHATRA_HI.get(x["nakshatra"], x["nakshatra"]) if lang == "hi" else x["nakshatra"]
    wins = [_window_view(w, lang, t) for w in x["windows"]]
    return {
        "date": _d(x["date"]), "weekday": weekday_name(x["weekday"], lang), "status": x["status"],
        "tag": t["best_tag"] if x["status"] == "best" else t["okay_tag"],
        "tithi_nak": f"{_tithi(x['tithi'], lang)} · {nak}",
        "site": f"{_tithi(x['tithi'], lang)} · {nak} · {weekday_name(x['weekday'], lang)}",
        "windows": wins, "first": wins[0] if wins else None,
    }


def _avoid_reason(x: dict) -> str:
    if x["nak_bad"]:
        return "r_nak"
    if x["tithi_bad"]:
        return "r_tithi"
    if x["day_bad"]:
        return "r_day"
    rej = x["rejected"]
    if rej:
        return {"tara_bad": "r_tara", "chandra_bad": "r_chandra"}[max(rej, key=rej.get)]
    return "r_time"


def build_context(ev: dict, person: dict, lang: str, is_sample: bool = False) -> dict:
    lang = "hi" if lang == "hi" else "en"
    act = ACTIVITY_TEXT[ev["activity"]]
    t = {**COMMON[lang], **act[lang]}
    avoid = OrderedDict((k, []) for k in ("r_nak", "r_tithi", "r_day", "r_tara", "r_chandra", "r_time"))
    for x in ev["days"]:
        if x["status"] == "avoid":
            avoid[_avoid_reason(x)].append(_d(x["date"])[:5])
    pe = ev["person"]
    return {
        "t": t, "lang": lang, "is_sample": is_sample, "fonts": os.path.join(BASE_DIR, "fonts"),
        "person": {**person, "dob": _d(person["dob"]), "nak": nak_name(pe["nakshatra"], lang), "pada": pe["pada"],
                   "rashi": sign_name(pe["moon_sign"], lang)},
        "window": f"{_d(ev['start'])} – {_d(ev['end'])}",
        "summary": t["summary"].format(b=ev["counts"]["best"], o=ev["counts"]["ok"], a=ev["counts"]["avoid"]),
        "top": [_day_view(x, lang, t) for x in ev["top"]],
        "good": [_day_view(x, lang, t) for x in ev["days"] if x["status"] in ("best", "ok")],
        "avoid": [(t[k], v) for k, v in avoid.items() if v],
        "months": _calendar(ev, lang), "week_head": WEEK_HEAD[lang],
        "yog_url": f"{SITE}/reports/{act['yog_slug']}",
        "muhurat_url": f"{SITE}{'/hi' if lang == 'hi' else ''}{act['muhurat_path']}",
        "times_note": t["times_note"].format(c=person.get("pob", "")),
    }


def render_personal_muhurat_pdf(ev: dict, person: dict, lang: str, output_path: str, is_sample: bool = False) -> str:
    from weasyprint import HTML
    env = Environment(loader=FileSystemLoader(os.path.join(BASE_DIR, "templates")),
                      autoescape=select_autoescape(["html"]))
    html = env.get_template("personal_muhurat_report.html").render(**build_context(ev, person, lang, is_sample))
    HTML(string=html, base_url=BASE_DIR).write_pdf(output_path)
    return output_path
