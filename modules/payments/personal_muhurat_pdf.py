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
        "kh": "Kharmas", "pk": "Panchak", "kh_s": "K", "pk_s": "P",
        "season_h": "Kharmas and Panchak",
        "season_kh": "<b>Kharmas ({r}):</b> the Sun is in Dhanu or Meen. Many families do not buy land or a home in this month. These days are never marked 'best'; use one only if the deal cannot wait.",
        "season_pk": "<b>Panchak:</b> the Moon is in Kumbh or Meen (about 5 days a month). Many people avoid starting property work then. Marked P in the calendar: {r}.",
        "season_none": "No Kharmas or Panchak falls in your dates.",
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
        "kh": "खरमास", "pk": "पंचक", "kh_s": "ख", "pk_s": "पं",
        "season_h": "खरमास और पंचक",
        "season_kh": "<b>खरमास ({r}):</b> सूर्य धनु या मीन राशि में होते हैं। इस महीने बहुत से परिवार जमीन या मकान नहीं खरीदते। ये दिन कभी 'शुभ' नहीं लिखे गए; इन्हें तभी चुनें जब सौदा टल न सके।",
        "season_pk": "<b>पंचक:</b> चंद्रमा कुंभ या मीन राशि में (हर महीने लगभग 5 दिन)। बहुत से लोग इसमें संपत्ति का काम शुरू नहीं करते। कैलेंडर में 'पं' से चिह्नित: {r}।",
        "season_none": "आपकी तारीखों में खरमास या पंचक नहीं है।",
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
    "property": {
        "en": {
            "title": "Best Time to Buy Land or a Home and Do the Registry, as per Your Kundali",
            "subtitle": "Plot, land, flat or house: personal dates from your own birth chart",
            "how1": "<b>Property purchase muhurat:</b> tithi, weekday, nakshatra, yoga and karana, the same rules as the jyotishasha.com property muhurat pages.",
            "how2": "<b>Your Kundali:</b> Tara bal (the day's nakshatra counted from your janm nakshatra) and Chandra bal (the Moon's house from your Moon sign).",
            "how3": "<b>The exact time:</b> only Amrit, Shubh, Labh Chaughadiya or Abhijit, with Rahu Kaal, Gulika, Yamaganda and Bhadra removed. A fixed (sthir) lagna, good for things meant to last, gets preference.",
            "lagna_good": "Fixed lagna {l}: good for land and home", "lagna_other": "Lagna {l}",
            "tips": "On the day",
            "tip_list": [
                "Sign the registry or pay the token/booking amount inside the time window: that is the moment the muhurat counts from.",
                "Before leaving for the registry office, light a diya at home and offer a short prayer to Ganesh ji.",
                "If the registry office can only give another date, pick the nearest green or yellow date in the calendar and use its time.",
            ],
            "more": "More for you",
            "more1": "Land and home yogas in your Kundali (Property Report, ₹99):",
            "more2": "Property muhurat for the coming months (free):",
            "plan_h": "Your 3-step plan", "plan_note": "Registry time is kept inside registry-office hours (10:00 – 17:30).",
            "token": "Token / bayana", "registry": "Registry", "possession": "Possession / keys",
            "bonus_h": "Next step: Bhoomi Pujan and Grah Pravesh",
            "bonus_note": "Bought a plot? Start construction with Bhoomi Pujan. Bought a house or flat? Enter with Grah Pravesh. Dates after your registry, from your own Kundali:",
            "bhoomi": "Bhoomi Pujan", "grah": "Grah Pravesh",
            "disclaimer": "This report is based on Vedic astrology for guidance only. Check the papers, title and legal terms of the property as usual.",
        },
        "hi": {
            "title": "कुंडली अनुसार जमीन/मकान खरीद और रजिस्ट्री का शुभ समय",
            "subtitle": "प्लॉट, जमीन, फ्लैट या मकान: आपकी अपनी कुंडली से व्यक्तिगत तारीखें",
            "how1": "<b>संपत्ति खरीद मुहूर्त:</b> तिथि, वार, नक्षत्र, योग और करण, वही नियम जो jyotishasha.com के संपत्ति मुहूर्त पेज पर हैं।",
            "how2": "<b>आपकी कुंडली:</b> तारा बल (आपके जन्म नक्षत्र से उस दिन का नक्षत्र) और चंद्र बल (आपकी राशि से चंद्रमा का भाव)।",
            "how3": "<b>सही समय:</b> सिर्फ़ अमृत, शुभ, लाभ चौघड़िया या अभिजित, राहु काल, गुलिक, यमगंड और भद्रा हटाकर। स्थिर लग्न (टिकने वाली चीज़ों के लिए शुभ) को प्राथमिकता।",
            "lagna_good": "स्थिर लग्न {l}: जमीन-मकान के लिए शुभ", "lagna_other": "लग्न {l}",
            "tips": "उस दिन क्या करें",
            "tip_list": [
                "रजिस्ट्री पर हस्ताक्षर या टोकन/बयाना इसी समय में दें: मुहूर्त उसी क्षण से माना जाता है।",
                "रजिस्ट्री ऑफिस जाने से पहले घर में दीपक जलाएँ और गणेश जी से छोटी प्रार्थना करें।",
                "अगर रजिस्ट्री ऑफिस दूसरी तारीख ही दे, तो कैलेंडर में सबसे पास की हरी या पीली तारीख चुनें और उसका समय लें।",
            ],
            "more": "आपके लिए और",
            "more1": "आपकी कुंडली में भूमि और घर के योग (प्रॉपर्टी रिपोर्ट, ₹99):",
            "more2": "आने वाले महीनों के संपत्ति मुहूर्त (मुफ़्त):",
            "plan_h": "आपका 3 कदम का प्लान", "plan_note": "रजिस्ट्री का समय रजिस्ट्री ऑफिस के समय (10:00 – 17:30) के अंदर रखा गया है।",
            "token": "टोकन / बयाना", "registry": "रजिस्ट्री", "possession": "कब्ज़ा / चाबी",
            "bonus_h": "अगला कदम: भूमि पूजन और गृह प्रवेश",
            "bonus_note": "प्लॉट लिया है? निर्माण भूमि पूजन से शुरू करें। मकान या फ्लैट लिया है? गृह प्रवेश से प्रवेश करें। आपकी रजिस्ट्री के बाद की तारीखें, आपकी अपनी कुंडली से:",
            "bhoomi": "भूमि पूजन", "grah": "गृह प्रवेश",
            "disclaimer": "यह रिपोर्ट वैदिक ज्योतिष पर आधारित मार्गदर्शन है। संपत्ति के कागज़, मालिकाना हक और कानूनी शर्तें हमेशा की तरह जाँच लें।",
        },
        "yog_slug": "property_report", "muhurat_path": "/panchang/muhurat/property-purchase-muhurat",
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
        "flags": [t["kh"]] * bool(x.get("kharmas")) + [t["pk"]] * bool(x.get("panchak")),
    }


def _ranges(dates: list) -> list:
    """['2026-12-18', '2026-12-19', '2026-12-21'] -> ['18-12 – 19-12', '21-12']"""
    from datetime import date as _date
    out, run = [], []
    for s in dates:
        d = _date.fromisoformat(s)
        if run and (d - run[-1]).days == 1:
            run.append(d)
            continue
        if run:
            out.append(run)
        run = [d]
    if run:
        out.append(run)
    f = lambda d: d.strftime("%d-%m")
    return [f(r[0]) if len(r) == 1 else f"{f(r[0])} – {f(r[-1])}" for r in out]


def _mark_calendar(months: list, ev: dict, t: dict) -> list:
    import calendar as _cal
    from datetime import date as _date
    by_date = {x["date"]: x for x in ev["days"]}
    start = _date.fromisoformat(ev["start"])
    y, m = start.year, start.month
    for mo in months:
        for wk, row in zip(_cal.Calendar(firstweekday=6).monthdatescalendar(y, m), mo["weeks"]):
            for d, c in zip(wk, row):
                x = by_date.get(d.isoformat()) if d.month == m else None
                c["mark"] = (t["kh_s"] if x and x.get("kharmas") else "") + (t["pk_s"] if x and x.get("panchak") else "")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def _plan_view(ev: dict, lang: str, t: dict) -> list:
    plan = ev.get("plan") or {}
    rows = []
    for k in ("token", "registry", "possession"):
        x = plan.get(k)
        if x:
            w = x["window"]
            rows.append({"label": t[k], "date": _d(x["date"]), "weekday": weekday_name(x["weekday"], lang),
                         "time": f"{w['start']} – {w['end']}",
                         "flags": [t["kh"]] * bool(x["kharmas"]) + [t["pk"]] * bool(x["panchak"])})
    return rows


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


def _season(ev: dict, t: dict) -> list:
    if ev["activity"] not in ("property",):
        return []
    kh = [x["date"] for x in ev["days"] if x.get("kharmas")]
    pk = [x["date"] for x in ev["days"] if x.get("panchak")]
    out = []
    if kh:
        out.append(t["season_kh"].format(r=", ".join(_ranges(kh))))
    if pk:
        out.append(t["season_pk"].format(r=", ".join(_ranges(pk))))
    return out or [t["season_none"]]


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
        "months": _mark_calendar(_calendar(ev, lang), ev, t), "week_head": WEEK_HEAD[lang],
        "plan": _plan_view(ev, lang, t),
        "bonus": [(t[k2], [_day_view(x, lang, t) for x in ev.get(k1) or []])
                  for k1, k2 in (("bhoomi_pujan", "bhoomi"), ("grah_pravesh", "grah")) if ev.get(k1)],
        "season": _season(ev, t),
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
