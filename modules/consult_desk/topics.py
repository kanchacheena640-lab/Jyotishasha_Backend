"""Question topic -> which houses, significators and divisional charts matter."""
from __future__ import annotations

import re

# houses are D1 houses; vargas are added to D1 + D9, which every question gets.
TOPICS = {
    "marriage": {"houses": [7, 2, 4, 8, 11], "karakas": ["Venus", "Jupiter"], "vargas": []},
    "love": {"houses": [5, 7, 11], "karakas": ["Venus", "Moon", "Mars"], "vargas": []},
    "career": {"houses": [10, 6, 2, 11], "karakas": ["Sun", "Saturn", "Mercury"], "vargas": ["D10"]},
    "business": {"houses": [7, 10, 2, 11], "karakas": ["Mercury", "Jupiter", "Saturn"], "vargas": ["D10", "D2"]},
    "money": {"houses": [2, 11, 5, 9, 6], "karakas": ["Jupiter", "Venus"], "vargas": ["D2", "D10"]},
    "children": {"houses": [5, 9, 2, 11], "karakas": ["Jupiter"], "vargas": ["D7"]},
    "property": {"houses": [4, 2, 11], "karakas": ["Mars", "Venus", "Saturn"], "vargas": ["D4"]},
    "education": {"houses": [4, 5, 9], "karakas": ["Mercury", "Jupiter"], "vargas": ["D24"]},
    "health": {"houses": [1, 6, 8, 12], "karakas": ["Sun", "Moon", "Saturn"], "vargas": ["D30"]},
    "foreign": {"houses": [12, 9, 7, 4], "karakas": ["Rahu", "Moon"], "vargas": ["D4", "D10"]},
    "parents": {"houses": [4, 9, 10], "karakas": ["Sun", "Moon"], "vargas": ["D12"]},
    "legal": {"houses": [6, 7, 8, 12], "karakas": ["Mars", "Saturn"], "vargas": ["D30"]},
    # The free challenge questions name no matter: the chart has to show which one it is.
    "present": {"houses": [1, 2, 4, 6, 7, 8, 10, 12], "karakas": ["Moon", "Saturn", "Mars", "Venus", "Jupiter"],
                "vargas": ["D10"]},
    "general": {"houses": [1, 5, 9, 10], "karakas": ["Sun", "Moon", "Jupiter"], "vargas": ["D10"]},
}

# First match wins, so the more specific topics come first.
_KEYWORDS = (
    ("children", r"santan|sant[aā]n|bach+[ae]|baby|child|pregnan|garbh|ivf|संतान|सन्तान|बच्च|गर्भ|बेटा|बेटी"),
    ("legal", r"court|case|legal|mukad|kanoon|police|jail|divorce|talaq|talak|कोर्ट|मुकदम|केस|तलाक|कानून"),
    ("foreign", r"abroad|foreign|visa|videsh|canada|usa|immigra|विदेश|वीज़?ा"),
    ("education", r"study|studies|exam|padh?ai|college|school|educat|neet|jee|upsc|पढ़ाई|पढाई|परीक्षा|शिक्षा"),
    ("property", r"property|ghar\b|makan|house|home|flat|plot|zameen|jameen|vehicle|gaa?di|घर|मकान|ज़?मीन|संपत्ति|प्लॉट|गाड़ी"),
    ("business", r"business|vyapar|vyapaar|dukan|shop|startup|partnership|dhandha|व्यापार|बिज़?नेस|दुकान|धंधा"),
    ("career", r"career|job|naukri|promotion|transfer|salary|boss|office|नौकरी|करियर|कैरियर|प्रमोशन|जॉब"),
    ("love", r"love|girlfriend|boyfriend|\bgf\b|\bbf\b|breakup|patch ?-?up|pyaa?r|relationship|\bex\b|प्यार|प्रेम|ब्रेकअप"),
    ("marriage", r"marriage|marry|shaa?di|vivah|rishta|husband|wife|pati\b|patni|spouse|शादी|विवाह|रिश्त|पति|पत्नी"),
    ("money", r"money|paisa|paise|paiso|kharch|kamai|tangi\b|dhan\b|loan|karz|debt|wealth|income|invest|share market|पैसा|पैसे|पैसों|पैसो|खर्च|ख़र्च|कमाई|तंगी|धन|कर्ज|क़र्ज|आय"),
    ("health", r"health|disease|bimar|beemar|sehat|illness|surgery|operation|depress|स्वास्थ्य|सेहत|बीमार|रोग|ऑपरेशन"),
    ("parents", r"mother|father|parents|mata|pita\b|maa\b|papa\b|माता|पिता|माँ"),
    # "Usse baat kyu nahi hoti?": somebody dear who is not named. Last, so that a named matter wins.
    ("love", r"\b(?:us|un)(?:se|ko|ka|ki|ke|ne)\b|\b(?:wo|woh|vo|voh) (?:mujh|mere|wapas|vapas)|baat (?:\w+ )?(?:nahi|nahin|band)|"
             r"(?:wapas|vapas|wapis) (?:aa|aye|laut)|naraa?z|ignor|\bblock|come back|\b(?:him|her|she)\b|\b(?:will|is|does|did) he\b|"
             r"उससे|उनसे|उसने|उसको|वो मु|वह मु|बात (?:क्यों )?(?:नहीं|बंद)|वापस (?:आ|लौट)|नाराज"),
)


def detect_topic(question: str) -> str:
    text = (question or "").lower()
    for topic, pattern in _KEYWORDS:
        if re.search(pattern, text):
            return topic
    return "general"
