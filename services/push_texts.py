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

# The titles are a small fixed list (owner, 2027-01-02): the title says what kind of notice it is,
# the body one short line of fact, without "tap to see". Add a kind here rather than writing a title of its own.
ASTROLOGER_TITLE = ("Alert from Astrologer", "ज्योतिषी का अलर्ट")
EVENT_TITLES = (
    ("Ekadashi", ("Next Ekadashi", "अगली एकादशी")),
    ("Pradosh", ("Next Pradosh", "अगला प्रदोष")),
    ("Chaturthi", ("Next Chaturthi", "अगली चतुर्थी")),
    ("Shivratri", ("Next Shivratri", "अगली शिवरात्रि")),
    ("Amavasya", ("Next Amavasya", "अगली अमावस्या")),
    ("Purnima", ("Next Purnima", "अगली पूर्णिमा")),
    ("Kharmas", ("Kharmas", "खरमास")),
    ("", ("Next Festival", "अगला पर्व")),
)
HOUSE = [
    ("1st", "पहले"), ("2nd", "दूसरे"), ("3rd", "तीसरे"), ("4th", "चौथे"), ("5th", "पाँचवें"), ("6th", "छठे"),
    ("7th", "सातवें"), ("8th", "आठवें"), ("9th", "नौवें"), ("10th", "दसवें"), ("11th", "ग्यारहवें"), ("12th", "बारहवें"),
]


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


def event_text(name: str, day: Optional[str], lang: str, on: Optional[date] = None) -> Text:
    title = next(t for key, t in EVENT_TITLES if key in (name or ""))
    when = ", ".join(x for x in (_pick(DAY[day], lang) if day in DAY else "", f"{on:%d-%m-%Y}" if on else "") if x)
    body = " · ".join(x for x in (event_name(name, lang), when) if x)
    return _pick(title, lang), body


def transit_text(planet: str, house: int, lang: str) -> Text:
    """Sent the evening before, so the planet moves tomorrow."""
    place = _pick(HOUSE[house - 1], lang)
    if lang == "hi":
        body = f"{PLANET_HI.get(planet, planet)} कल आपके {place} भाव में आएगा"
    else:
        body = f"{planet} enters your {place} house tomorrow"
    return _pick(ASTROLOGER_TITLE, lang), body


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
    return ("आज का पंचांग" if hi else "Today's Panchang"), "\n".join(x for x in lines if x)


def panchak_text(day: Optional[str], lang: str) -> Text:
    when = _pick(DAY.get(day, DAY[TODAY]), lang)
    if lang == "hi":
        return "पंचक", f"{when} से शुरू · निर्माण, लकड़ी जुटाना और दक्षिण की यात्रा टालें"
    return "Panchak", f"Starts {when.lower()} · Put off building work, collecting wood and travel to the south"


def _phase(maha: str, antar: str, lang: str) -> str:
    if lang == "hi":
        return f"{PLANET_HI.get(maha, maha)} महादशा, {PLANET_HI.get(antar, antar)} अंतर्दशा"
    return f"{maha} Mahadasha, {antar} Antardasha"


def dasha_soon_text(maha: str, antar: str, start: date, lang: str) -> Text:
    phase, day = _phase(maha, antar, lang), start.strftime("%d-%m-%Y")
    if lang == "hi":
        return "आपकी दशा", f"{phase} · {day} से शुरू"
    return "Your Dasha", f"{phase} · Starts on {day}"


def dasha_started_text(maha: str, antar: str, lang: str) -> Text:
    phase = _phase(maha, antar, lang)
    if lang == "hi":
        return "आपकी दशा", f"{phase} · आज से शुरू"
    return "Your Dasha", f"{phase} · Starts today"


def month_text(day: date, lang: str) -> Text:
    month = _pick(MONTH[day.month - 1], lang)
    if lang == "hi":
        return f"आपका {month} तैयार है", "देखिए इस महीने आपके लिए क्या साथ देगा और कहाँ धीरे चलना है।"
    return f"Your {month} is ready", "See what supports you this month and where to go slow."
