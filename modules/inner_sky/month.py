"""What this month is like on the six paths, for members. Rules and fixed texts, no AI.

The level of a path in a month comes from three layers: how the running antardasha treats the
house of the path, the small period (pratyantardasha) inside it, and Jupiter and Saturn over
that house in the middle of the month.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import List, Optional

from modules.dasha_phase.evidence import BENEFICS, dignity, quality, sub_periods
from modules.inner_sky.check import Facts, Sky, _house, _planet, _why
from modules.inner_sky.moon_days import moon_days
from modules.payments.baby_kundali_evidence import (
    CHANDRA_GOOD, TARA_GOOD, chandra_house, nakshatra_index, tara_bal,
)

PATH_HOUSE = {"love": 5, "marriage": 7, "mind": 1, "work": 10, "money": 11, "family": 4}

# path -> level (2 good, 1 mixed, 0 slow) -> two variants, used in turn from month to month.
TEXTS = {
    "love": {
        2: [("Feelings are easier to say this month. If you have been waiting to speak, choose one of the good days.",
             "इस महीने मन की बात कहना आसान है। कहने का इंतज़ार कर रहे हैं तो अच्छे दिनों में से एक चुनें।"),
            ("Someone gives you more time than before. Let it grow without naming it too soon.",
             "कोई आपको पहले से ज़्यादा समय देगा। इसे बढ़ने दें, नाम देने की जल्दी न करें।")],
        1: [("Warm one week and quiet the next. Watch what they do, not how fast they reply.",
             "एक हफ़्ता गर्मजोशी, अगला हफ़्ता चुप्पी। जवाब की रफ़्तार नहीं, उनका व्यवहार देखें।"),
            ("You are curious and unsure at the same time. One honest question will tell you more than ten guesses.",
             "मन में उत्सुकता भी है और झिझक भी। दस अंदाज़ों से ज़्यादा एक सीधा सवाल बताएगा।")],
        0: [("Not a month to push for an answer. Give the space you would like to get.",
             "जवाब के लिए ज़ोर देने का महीना नहीं है। जितनी जगह आप चाहते हैं, उतनी दें।"),
            ("Old feelings may come back for a few days. Let them pass before you write to anyone.",
             "पुरानी बातें कुछ दिन लौट सकती हैं। किसी को संदेश भेजने से पहले उन्हें गुज़र जाने दें।")],
    },
    "marriage": {
        2: [("A good month to meet families, fix a date or settle an old point between you two.",
             "परिवारों से मिलने, तारीख़ तय करने या आपस की पुरानी बात सुलझाने का अच्छा महीना है।"),
            ("You are heard better at home now. Say what you need in one clear sentence.",
             "घर में आपकी बात अब बेहतर सुनी जाएगी। जो चाहिए, एक साफ़ वाक्य में कहें।")],
        1: [("The bond is steady, but both of you are busy. Keep one evening a week for each other.",
             "रिश्ता ठीक है, पर दोनों व्यस्त हैं। हफ़्ते की एक शाम एक-दूसरे के लिए रखें।"),
            ("Talks move forward and then pause. The pause is not a no.",
             "बात आगे बढ़ती है, फिर रुकती है। रुकना इनकार नहीं है।")],
        0: [("Small things can sound bigger than they are. Leave the heavy talk for a better week.",
             "छोटी बातें बड़ी लग सकती हैं। भारी बातचीत किसी बेहतर हफ़्ते के लिए छोड़ें।"),
            ("Do not set a deadline for each other this month. Listen first, decide later.",
             "इस महीने एक-दूसरे को समय सीमा न दें। पहले सुनें, फ़ैसला बाद में करें।")],
    },
    "mind": {
        2: [("Your mind is lighter this month. Start the habit you have been planning.",
             "इस महीने मन हल्का रहेगा। जो आदत शुरू करने की सोच रहे थे, शुरू करें।"),
            ("You recover faster from a bad day now. Trust that and plan something you enjoy.",
             "बुरे दिन से आप अब जल्दी उबरते हैं। इस पर भरोसा करें और मन का कुछ तय करें।")],
        1: [("Good days and heavy days take turns. Keep your sleep time the same on both.",
             "अच्छे और भारी दिन बारी-बारी से आएँगे। दोनों में सोने का समय एक ही रखें।"),
            ("You think a lot this month. Write it down once instead of turning it over ten times.",
             "इस महीने सोच ज़्यादा चलेगी। दस बार दोहराने से अच्छा है, एक बार लिख लें।")],
        0: [("You need more rest than usual, and that is fine. Drop one thing that can wait.",
             "इस महीने आराम ज़्यादा चाहिए, और इसमें कुछ ग़लत नहीं। जो रुक सकता है, वो एक काम छोड़ दें।"),
            ("Fewer people and fewer plans will help. If it feels too heavy, talk to someone you trust.",
             "कम लोग और कम योजनाएँ मदद करेंगी। मन बहुत भारी लगे तो किसी भरोसेमंद से बात करें।")],
    },
    "work": {
        2: [("Your work is noticed this month. Ask for the role, the raise or the meeting.",
             "इस महीने आपका काम नज़र में रहेगा। पद, बढ़ोतरी या मुलाक़ात, जो चाहिए माँगें।"),
            ("A good month to launch, apply or show finished work.",
             "नया काम शुरू करने, आवेदन देने या पूरा काम दिखाने का अच्छा महीना है।")],
        1: [("Extra work is likely. Talk about role or pay in writing before you accept more.",
             "काम बढ़ सकता है। और काम लेने से पहले पद या वेतन की बात लिखित में करें।"),
            ("Progress comes from finishing. Close two old tasks before you open a new one.",
             "तरक्की पूरा करने से आएगी। नया काम खोलने से पहले दो पुराने काम बंद करें।")],
        0: [("Replies come late this month. Prepare quietly and do not leave a job in anger.",
             "इस महीने जवाब देर से आएँगे। चुपचाप तैयारी करें और गुस्से में नौकरी न छोड़ें।"),
            ("Keep a record of what you do. It will help you when the review comes.",
             "अपने काम का हिसाब रखें। समीक्षा के समय यही काम आएगा।")],
    },
    "money": {
        2: [("Income has support this month. Move a part of it to savings on the same day.",
             "इस महीने आमदनी को साथ मिलता है। उसी दिन एक हिस्सा बचत में डालें।"),
            ("A good month to ask for a pending payment or to agree on a price.",
             "रुका हुआ भुगतान माँगने या दाम तय करने का अच्छा महीना है।")],
        1: [("Money comes and goes at the same speed. Decide your three main expenses in advance.",
             "पैसा जिस रफ़्तार से आएगा, उसी से जाएगा। तीन बड़े ख़र्च पहले से तय कर लें।"),
            ("One family expense is likely. Keep a small amount aside for it.",
             "परिवार का एक ख़र्च आ सकता है। उसके लिए थोड़ी रक़म अलग रखें।")],
        0: [("Hold back this month. No new loan, no guarantee for others, no quick scheme.",
             "इस महीने हाथ रोकें। न नया क़र्ज़, न किसी की गारंटी, न जल्दी पैसे वाली योजना।"),
            ("Check your bills and payments once. You are likely to find something to stop.",
             "अपने बिल और भुगतान एक बार जाँचें। बंद करने लायक़ कुछ ज़रूर मिलेगा।")],
    },
    "family": {
        2: [("Home gives you strength this month. Plan the visit, the function or the repair.",
             "इस महीने घर से ताक़त मिलेगी। मिलने जाना, कार्यक्रम या मरम्मत तय करें।"),
            ("Elders are open to your view now. A good time for a family decision.",
             "बड़े अभी आपकी बात सुनने को तैयार हैं। परिवार के फ़ैसले के लिए अच्छा समय है।")],
        1: [("Home is comfortable but asks for time. One meal together each day is enough to begin.",
             "घर ठीक है, पर समय माँगता है। शुरुआत के लिए दिन में एक बार साथ खाना काफ़ी है।"),
            ("You are the one others call this month. Help, and also say when you are full.",
             "इस महीने सब आपको ही याद करेंगे। मदद करें, और थक जाएँ तो वो भी कहें।")],
        0: [("Duties at home may feel heavy. Share one of them with a clear request.",
             "घर की ज़िम्मेदारी भारी लग सकती है। साफ़ कहकर एक काम बाँट लें।"),
            ("Old matters may come up in talk. You do not have to settle them this month.",
             "पुरानी बातें फिर उठ सकती हैं। उन्हें इसी महीने सुलझाना ज़रूरी नहीं है।")],
    },
}


def _touch(f: Facts, planet: str, house: int) -> int:
    if not f.chart.touches(planet, house):
        return 0
    if planet in BENEFICS or dignity(planet, f.chart.planets[planet]["sign"]) > 0:
        return 1
    return -1


def level_of(score: int) -> int:
    return 2 if score >= 2 else 1 if score >= 0 else 0


def _good_days(f: Facts, start: date, end: date, moon_fn) -> List[str]:
    moon = f.chart.planets["Moon"]
    out, d = [], start
    while d <= end:
        sign, nakshatra = moon_fn(d)
        if tara_bal(moon["nakshatra"], nakshatra) in TARA_GOOD and chandra_house(moon["sign"], sign) in CHANDRA_GOOD:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _moon(d: date) -> tuple:
    from full_kundali_api import calculate_planet_positions

    moon = next(p for p in calculate_planet_positions(d.isoformat(), "12:00", 28.61, 77.21) if p["name"] == "Moon")
    return int(moon["longitude"] // 30), nakshatra_index(moon["nakshatra"])


def month_view(kundali: dict, born: date, today: date, sky: Optional[Sky] = None, moon_fn=_moon) -> dict:
    """The calendar month of `today`. `good_days` are the days in the next 30 when Tara and Chandra bal are both good."""
    f = Facts(kundali, born, today, sky)
    last = today + timedelta(days=29)
    mid = today.replace(day=15)
    lord = f.now["antar"]
    small = next((s for s in sub_periods(lord, f.now["start"], f.now["end"]) if s["start"] <= today < s["end"]), None)
    small_lord = small["lord"] if small else lord
    ease = max(-1, min(1, quality(f.chart, f.now["maha"], lord)))
    paths = {}
    for path, house in PATH_HOUSE.items():
        score = ease + _touch(f, lord, house) + _touch(f, small_lord, house)
        jupiter = f.is_acting("Jupiter", house, mid, f.lagna)
        saturn = f.is_acting("Saturn", house, mid, f.lagna)
        level = level_of(score + jupiter - saturn)
        text = TEXTS[path][level][(today.year * 12 + today.month) % 2]
        if jupiter or saturn:
            why = _why("{t} is acting on your {h} house this month, and {p}’s small period is running.",
                       "इस महीने {t} का असर आपके {h} भाव पर है, और {p} का छोटा दौर चल रहा है।",
                       t=(("Jupiter and Saturn", "गुरु और शनि") if jupiter and saturn
                          else _planet("Jupiter" if jupiter else "Saturn")),
                       h=_house(house), p=_planet(small_lord))
            if jupiter and saturn:
                why = why[0].replace(" is acting", " are acting", 1), why[1]
        else:
            why = _why("{p}’s small period is running inside {q}’s sub-period.",
                       "{q} की अंतर्दशा के भीतर {p} का छोटा दौर चल रहा है।", p=_planet(small_lord), q=_planet(lord))
        paths[path] = {"level": level, "text": dict(zip(("en", "hi"), text)), "why": dict(zip(("en", "hi"), why))}
    return {"month": today.strftime("%Y-%m"), "paths": paths, "good_days": _good_days(f, today, last, moon_fn),
            "now": moon_days(f.chart.planets["Moon"]["sign"], today, moon_fn)}
