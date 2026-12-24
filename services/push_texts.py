"""Every word of the daily 6 AM and 6 PM notifications, in English and in Hindi, never both in one message."""
from datetime import date
from typing import Optional, Tuple

from services.ekadashi_engine import EKADASHI_MAP
from services.muhurth_engine import TITHI_HI
from services.relative_day import TODAY, TOMORROW, YESTERDAY

Text = Tuple[str, str]  # (title, body)

DAY = {
    TODAY: ("Today", "आज"),
    TOMORROW: ("Tomorrow", "कल"),
    YESTERDAY: ("Yesterday", "बीते कल"),
}

# AstroEvent keeps only the English name.
EVENT_HI = {
    "Amavasya": "अमावस्या",
    "Purnima": "पूर्णिमा",
    "Shukla Pradosh Vrat": "शुक्ल प्रदोष व्रत",
    "Krishna Pradosh Vrat": "कृष्ण प्रदोष व्रत",
    "Ganesh Chaturthi": "गणेश चतुर्थी",
    "Vinayaka Chaturthi": "विनायक चतुर्थी",
    "Sankashti Chaturthi": "संकष्टी चतुर्थी",
    "Angarki Sankashti Chaturthi": "अंगारकी संकष्टी चतुर्थी",
    "Masik Shivratri": "मासिक शिवरात्रि",
    "Maha Shivratri": "महाशिवरात्रि",
    "Kharmas Begins": "खरमास आरंभ",
    "Kharmas Ends": "खरमास समाप्त",
}
_EKADASHI_HI = {en: hi for en, hi in EKADASHI_MAP.values()}
_EKADASHI_HI.update({"Padmini": "पद्मिनी", "Parama": "परमा"})

PLANET_HI = {
    "Sun": "सूर्य", "Moon": "चंद्र", "Mars": "मंगल", "Mercury": "बुध",
    "Jupiter": "गुरु", "Venus": "शुक्र", "Saturn": "शनि", "Rahu": "राहु", "Ketu": "केतु",
}
MONTH = [
    ("January", "जनवरी"), ("February", "फ़रवरी"), ("March", "मार्च"), ("April", "अप्रैल"),
    ("May", "मई"), ("June", "जून"), ("July", "जुलाई"), ("August", "अगस्त"),
    ("September", "सितंबर"), ("October", "अक्टूबर"), ("November", "नवंबर"), ("December", "दिसंबर"),
]

EVENT_BODY = {
    "ekadashi": ("See the fasting rules and the parana time. Share it with your family.",
                 "व्रत विधि और पारण का समय देखें। परिवार को भी बताएँ।"),
    "pradosh": ("See Pradosh Kaal and the puja time. Share it with your family.",
                "प्रदोष काल और पूजा का समय देखें। परिवार को भी बताएँ।"),
    "kharmas": ("See the dates and which good works to avoid until it is over.",
                "तारीख़ें देखें और जानें कि इस दौरान कौन से शुभ काम न करें।"),
    None: ("See the timings, and share it with your family so that no one misses it.",
           "समय देखें और परिवार को भी बताएँ, ताकि कोई भूले नहीं।"),
}


def lang_of(user) -> str:
    """The language the user chose in the app; English while it is unknown."""
    lang = (getattr(user, "lang", None) or "").strip().lower()
    return "hi" if lang == "hi" else "en"


def _pick(pair, lang: str) -> str:
    return pair[1] if lang == "hi" else pair[0]


def event_name(name: str, lang: str) -> str:
    # The engine adds "Ekadashi" to names that already end with it.
    name = (name or "").strip().replace("Ekadashi Ekadashi", "Ekadashi")
    if lang != "hi":
        return name
    if name in EVENT_HI:
        return EVENT_HI[name]
    if name.endswith("Ekadashi"):
        # "Trisparsha Mahadwadashi, Yogini Ekadashi" is Yogini Ekadashi to a reader.
        own = name[: -len("Ekadashi")].split(",")[-1].strip()
        return f"{_EKADASHI_HI[own]} एकादशी" if own in _EKADASHI_HI else "एकादशी"
    for en, hi in (("Pradosh", "प्रदोष व्रत"), ("Sankashti", "संकष्टी चतुर्थी"), ("Chaturthi", "चतुर्थी"),
                   ("Shivratri", "शिवरात्रि"), ("Amavasya", "अमावस्या"), ("Purnima", "पूर्णिमा")):
        if en in name:
            return hi
    return "पर्व"


def event_text(name: str, day: Optional[str], kind: Optional[str], lang: str) -> Text:
    label = event_name(name, lang)
    when = _pick(DAY[day], lang) if day in DAY else ""
    title = f"{when} {label}" if lang == "hi" else f"{label} {when}"
    return title.strip(), _pick(EVENT_BODY[kind], lang)


def panchang_text(tithi: Optional[str], good: Optional[str], avoid: Optional[str], lang: str) -> Text:
    """Lines without a value (Abhijit on some days) are left out."""
    hi = lang == "hi"
    if hi and tithi:
        tithi = TITHI_HI.get(tithi.split()[-1])
    if hi:  # the engine writes "11:44 to 12:26"
        good, avoid = (t and t.replace(" to ", " से ") for t in (good, avoid))
    lines = [
        tithi and (f"तिथि: {tithi}" if hi else f"Tithi: {tithi}"),
        good and (f"शुभ समय: {good}" if hi else f"Good time: {good}"),
        avoid and (f"राहु काल: {avoid}" if hi else f"Rahu Kaal: {avoid}"),
    ]
    return ("🌅 आज का पंचांग" if hi else "🌅 Today's Panchang"), "\n".join(x for x in lines if x)


def panchak_text(day: Optional[str], lang: str) -> Text:
    when = _pick(DAY.get(day, DAY[TODAY]), lang)
    if lang == "hi":
        return f"{when} से पंचक", "पंचक में निर्माण, लकड़ी जुटाना और दक्षिण की यात्रा टालें।"
    return f"Panchak starts {when.lower()}", "Put off building work, collecting wood and travel to the south."


def _phase(maha: str, antar: str, lang: str) -> str:
    if lang == "hi":
        return f"{PLANET_HI.get(maha, maha)} महादशा, {PLANET_HI.get(antar, antar)} अंतर्दशा"
    return f"{maha} Mahadasha, {antar} Antardasha"


def dasha_soon_text(maha: str, antar: str, start: date, lang: str) -> Text:
    phase, day = _phase(maha, antar, lang), start.strftime("%d-%m-%Y")
    if lang == "hi":
        return "5 दिन में आपका नया दौर", f"{phase} {day} से शुरू होगी। देखिए क्या बदलेगा।"
    return "Your new phase starts in 5 days", f"{phase} starts on {day}. See what will change."


def dasha_started_text(maha: str, antar: str, lang: str) -> Text:
    phase = _phase(maha, antar, lang)
    if lang == "hi":
        return "आज से आपका नया दौर", f"{phase} शुरू हुई है। देखिए क्या बदला।"
    return "A new phase of your life begins today", f"{phase} has started. See what changed."


def month_text(day: date, lang: str) -> Text:
    month = _pick(MONTH[day.month - 1], lang)
    if lang == "hi":
        return f"आपका {month} तैयार है", "देखिए इस महीने आपके लिए क्या साथ देगा और कहाँ धीरे चलना है।"
    return f"Your {month} is ready", "See what supports you this month and where to go slow."
