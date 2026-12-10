"""Report focus (topic) for the Rs51 numerology report.

The website sends `focus` from the page the order came from (job change, government job, love...).
It is stored on the order as partner_payload={"focus": key} (no partner data for this product).
Each focus changes the title, the six headings, the per-section guidance and the month-table themes.
"""
from __future__ import annotations

DEFAULT_FOCUS = "general"

_PROFILE = {"en": "Your Numbers and Lo Shu Grid", "hi": "आपके अंक और लो शू ग्रिड"}

FOCUS = {
    "general": {
        "title": {"en": "Personal Numerology Report", "hi": "व्यक्तिगत अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "your nature, work, relationships and {year}",
                     "hi": "आपका स्वभाव, काम, रिश्ते और {year}"},
        "sections": {
            "en": ["Your Numerology Profile and Lo Shu Grid", "Nature and Natural Strengths",
                   "Work, Career and Money", "Relationships and Family",
                   "Personal Year {year}: What to Focus On", "Practical Steps for {year}"],
            "hi": ["आपकी अंक ज्योतिष प्रोफ़ाइल और लो शू ग्रिड", "स्वभाव और स्वाभाविक ताकतें", "काम, करियर और पैसा",
                   "रिश्ते और परिवार", "{year} का व्यक्तिगत वर्ष: किस पर ध्यान दें", "{year} के लिए व्यावहारिक कदम"],
        },
        "guide": "Cover nature, work and money, and relationships evenly.",
        "months": "general",
    },
    "career": {
        "title": {"en": "Career Numerology Report", "hi": "करियर अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "which career and work style suit you, and how {year} looks for work",
                     "hi": "कौन सा करियर और काम का तरीका आपको सूट करता है, और {year} काम के लिए कैसा है"},
        "sections": {
            "en": [_PROFILE["en"], "Your Work Style and Real Strengths", "Career Fields That Suit Your Numbers",
                   "What Slows You Down at Work and How to Handle It", "Your Career in {year}, Month by Month",
                   "Practical Career Steps for {year}"],
            "hi": [_PROFILE["hi"], "आपका काम करने का तरीका और असली ताकत", "आपके अंकों के अनुसार उपयुक्त करियर क्षेत्र",
                   "काम में क्या रुकावट बनता है और उसे कैसे संभालें", "{year} में आपका करियर, महीने-दर-महीने",
                   "{year} के लिए करियर के व्यावहारिक कदम"],
        },
        "guide": ("The whole report answers the career question. Section 3 names 5-7 concrete fields or roles that fit "
                  "Mulank + Bhagyank (+ name number) and says why for each. Keep relationships out except where they "
                  "affect work."),
        "months": "work",
    },
    "job_change": {
        "title": {"en": "Job Change Numerology Report", "hi": "नौकरी बदलाव अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "whether and when a job change suits you in {year}",
                     "hi": "{year} में नौकरी बदलना आपके लिए सही है या नहीं, और कब"},
        "sections": {
            "en": [_PROFILE["en"], "Why You Feel Like a Change: What Your Numbers Show",
                   "Switch or Stay: How Your Numbers Lean", "What to Check Before You Switch",
                   "{year}: Better and Slower Months for a Change", "Practical Job Change Steps for {year}"],
            "hi": [_PROFILE["hi"], "बदलाव का मन क्यों: आपके अंक क्या दिखाते हैं",
                   "बदलें या टिकें: आपके अंक किस ओर झुकते हैं", "नौकरी बदलने से पहले क्या जाँचें",
                   "{year}: बदलाव के लिए बेहतर और धीमे महीने", "{year} में नौकरी बदलने के व्यावहारिक कदम"],
        },
        "guide": ("The whole report answers: should this person change jobs, what kind of next role suits them, and "
                  "which months of the year lean towards applying, interviewing, negotiating or waiting. Use the "
                  "Personal Month numbers (1, 5 = new starts/change; 4, 7 = prepare/review; 8 = negotiation/money; "
                  "9 = closing the old). Never promise an offer."),
        "months": "work",
    },
    "government_job": {
        "title": {"en": "Government Job Numerology Report", "hi": "सरकारी नौकरी अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "how well a government or stable job suits you and how to prepare in {year}",
                     "hi": "सरकारी या स्थिर नौकरी आपको कितनी सूट करती है और {year} में तैयारी कैसे करें"},
        "sections": {
            "en": [_PROFILE["en"], "Your Fit for Government and Stable Jobs", "A Preparation Style That Suits You",
                   "Departments and Roles That Match Your Numbers", "{year}: Months for Forms, Study and Revision",
                   "Practical Preparation Steps for {year}"],
            "hi": [_PROFILE["hi"], "सरकारी और स्थिर नौकरी के लिए आपकी उपयुक्तता", "आपके लिए सही तैयारी का तरीका",
                   "आपके अंकों से मेल खाते विभाग और पद", "{year}: फ़ॉर्म, पढ़ाई और रिवीज़न के महीने",
                   "{year} के लिए तैयारी के व्यावहारिक कदम"],
        },
        "guide": ("The whole report answers the government-job question: temperament fit (rules, routine, public "
                  "service, authority), study habits that suit the numbers (use repeated/missing Lo Shu numbers), "
                  "and 4-6 department/role types. Never predict exam results, selection or ranks."),
        "months": "work",
    },
    "job_vs_business": {
        "title": {"en": "Job vs Business Numerology Report", "hi": "नौकरी या बिज़नेस अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "whether a job or your own business suits you better, and how to move in {year}",
                     "hi": "आपके लिए नौकरी बेहतर है या अपना बिज़नेस, और {year} में कैसे आगे बढ़ें"},
        "sections": {
            "en": [_PROFILE["en"], "Employee or Owner: How Your Numbers Lean",
                   "If You Choose Business: Strengths, Risks and Suitable Types", "If You Stay in a Job: How to Grow",
                   "{year}: Months to Plan, Start or Wait", "Practical Steps for {year}"],
            "hi": [_PROFILE["hi"], "कर्मचारी या मालिक: आपके अंक किस ओर झुकते हैं",
                   "बिज़नेस चुनें तो: ताकत, जोखिम और उपयुक्त प्रकार", "नौकरी में रहें तो: कैसे आगे बढ़ें",
                   "{year}: योजना, शुरुआत या इंतज़ार के महीने", "{year} के लिए व्यावहारिक कदम"],
        },
        "guide": ("The whole report answers job vs business. Give a clear lean (job, business, or job first then side "
                  "business) with reasons from the facts, 3-5 business types that fit, and money-risk habits to "
                  "watch. Suggest testing small before quitting; no financial or investment advice."),
        "months": "work",
    },
    "love_marriage": {
        "title": {"en": "Love & Marriage Numerology Report", "hi": "प्रेम और विवाह अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "how you love, which partner numbers suit you and how {year} looks for relationships",
                     "hi": "आप प्यार कैसे करते हैं, कौन से पार्टनर अंक आपसे मेल खाते हैं और {year} रिश्तों के लिए कैसा है"},
        "sections": {
            "en": [_PROFILE["en"], "How You Love and What You Need", "Partner Numbers That Match You",
                   "Common Friction and How to Handle It", "Love and Marriage in {year}, Month by Month",
                   "Practical Relationship Steps for {year}"],
            "hi": [_PROFILE["hi"], "आप कैसे प्यार करते हैं और आपको क्या चाहिए", "आपसे मेल खाते पार्टनर अंक",
                   "आम टकराव और उन्हें कैसे संभालें", "{year} में प्रेम और विवाह, महीने-दर-महीने",
                   "{year} के लिए रिश्तों के व्यावहारिक कदम"],
        },
        "guide": ("The whole report answers the love/marriage question. Section 3 uses the partner-Mulank list in "
                  "FACTS (harmony / balanced / needs patience) and explains what each group feels like day to day. "
                  "Never predict a marriage date, a specific person, divorce or that a match will fail."),
        "months": "love",
    },
    # Rs101 Couple Numerology Report (product couple_numerology_report) only; the Rs51 product rejects it.
    "couple": {
        "title": {"en": "Couple Numerology Report", "hi": "दोनों की अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "how the two of you connect, talk and grow together, and how {year} looks for you both",
                     "hi": "आप दोनों का तालमेल, बातचीत और साथ बढ़ना कैसा है, और {year} आप दोनों के लिए कैसा है"},
        "sections": {
            "en": ["Your Two Profiles and Lo Shu Grids", "How You Connect: Your Mulank and Bhagyank Pairs",
                   "Communication and Everyday Strengths as a Pair", "Points of Friction and How to Handle Them",
                   "{year} for You Both, Month by Month", "Practical Steps for the Two of You in {year}"],
            "hi": ["आप दोनों की प्रोफ़ाइल और लो शू ग्रिड", "आपका तालमेल: मूलांक और भाग्यांक की जोड़ी",
                   "बातचीत और जोड़ी की रोज़मर्रा की ताकतें", "टकराव के बिंदु और उन्हें कैसे संभालें",
                   "{year} आप दोनों के लिए, महीने-दर-महीने", "{year} में आप दोनों के लिए व्यावहारिक कदम"],
        },
        "guide": ("The whole report is about this pair, not one person. Section 2 explains the Mulank pair and the "
                  "Bhagyank pair using the fit words in FACTS. Sections 3-4 use what one partner's Lo Shu grid has "
                  "that the other's lacks. Never predict a marriage date, divorce, or that the match will fail; "
                  "never say the couple should or should not marry."),
        "months": "love",
    },
    "wealth": {
        "title": {"en": "Money & Wealth Numerology Report", "hi": "धन और पैसा अंक ज्योतिष रिपोर्ट"},
        "question": {"en": "how you earn, spend and save, and how {year} looks for money",
                     "hi": "आप पैसा कैसे कमाते, खर्च करते और बचाते हैं, और {year} पैसे के लिए कैसा है"},
        "sections": {
            "en": [_PROFILE["en"], "Your Money Nature and Earning Style", "Spending, Saving and Where Money Leaks",
                   "Income Paths That Suit Your Numbers", "Money in {year}, Month by Month",
                   "Practical Money Steps for {year}"],
            "hi": [_PROFILE["hi"], "आपका पैसे वाला स्वभाव और कमाई का तरीका", "खर्च, बचत और पैसा कहाँ रुकता है",
                   "आपके अंकों के अनुसार कमाई के रास्ते", "{year} में पैसा, महीने-दर-महीने",
                   "{year} के लिए पैसे के व्यावहारिक कदम"],
        },
        "guide": ("The whole report answers the money question. Section 3 ties missing/repeated Lo Shu numbers to "
                  "concrete money habits (impulse buying, lending, delay, over-saving). No stock, crypto, lottery "
                  "or investment-product advice and no amounts; habits and planning only."),
        "months": "money",
    },
}

# Personal Month themes for the PDF month table, by topic family.
MONTH_THEMES = {
    "general": {
        "en": {1: "Start something new; take the first step", 2: "Patience, partnerships, listening",
               3: "Communicate, learn, share ideas", 4: "Plan, organise, steady work",
               5: "Change, travel, new contacts", 6: "Family, responsibility, home matters",
               7: "Reflect, study, rest and review", 8: "Money, effort, practical decisions",
               9: "Finish pending work, let go, give back"},
        "hi": {1: "नई शुरुआत, पहला कदम", 2: "धैर्य, साझेदारी, सुनना", 3: "बातचीत, सीखना, विचार साझा करना",
               4: "योजना, व्यवस्था, लगातार मेहनत", 5: "बदलाव, यात्रा, नए संपर्क",
               6: "परिवार, ज़िम्मेदारी, घर के काम", 7: "चिंतन, पढ़ाई, आराम और समीक्षा",
               8: "पैसा, मेहनत, व्यावहारिक फ़ैसले", 9: "अधूरे काम पूरे करना, छोड़ना, सेवा"},
    },
    "work": {
        "en": {1: "Apply, pitch, start a new role or project", 2: "Build ties with seniors; avoid rushed moves",
               3: "Interviews, presentations, visibility", 4: "Skill-building, documents, steady output",
               5: "Change, new openings, networking", 6: "Team duties; balance work and home",
               7: "Study, research, review your options", 8: "Negotiate pay, take responsibility",
               9: "Close old tasks; prepare for the next step"},
        "hi": {1: "आवेदन, नया काम या प्रोजेक्ट शुरू करें", 2: "सीनियर्स से तालमेल; जल्दबाज़ी न करें",
               3: "इंटरव्यू, प्रेज़ेंटेशन, पहचान", 4: "स्किल, दस्तावेज़, लगातार काम",
               5: "बदलाव, नए मौके, नेटवर्किंग", 6: "टीम की ज़िम्मेदारी; घर-काम संतुलन",
               7: "पढ़ाई, शोध, विकल्पों की समीक्षा", 8: "वेतन पर बात, ज़िम्मेदारी लें",
               9: "पुराने काम पूरे करें; अगले कदम की तैयारी"},
    },
    "love": {
        "en": {1: "Take the first step; say what you want", 2: "Closeness, listening, patience",
               3: "Fun, outings, open talk", 4: "Build trust and routine together",
               5: "New meetings; avoid impulsive moves", 6: "Family talks, commitment, home",
               7: "Space, reflection, honest review", 8: "Practical talks: money, plans, roles",
               9: "Heal old hurts; let go of what is over"},
        "hi": {1: "पहला कदम; अपनी बात कहें", 2: "नज़दीकी, सुनना, धैर्य", 3: "घूमना, मज़ा, खुलकर बात",
               4: "भरोसा और साथ की दिनचर्या", 5: "नई मुलाक़ातें; जल्दबाज़ी से बचें",
               6: "परिवार से बात, प्रतिबद्धता, घर", 7: "थोड़ी दूरी, चिंतन, ईमानदार समीक्षा",
               8: "व्यावहारिक बातें: पैसा, योजना, भूमिका", 9: "पुराने घाव भरें; जो ख़त्म है उसे छोड़ें"},
    },
    "money": {
        "en": {1: "Start a new income source", 2: "Save; avoid lending and rushed deals",
               3: "Sell, promote, earn from skills", 4: "Budget, clear dues, paperwork",
               5: "Watch impulse spending; explore options", 6: "Family and home expenses; plan them",
               7: "Review, learn, no big money moves", 8: "Effort pays; ask for what you earned",
               9: "Close loans and old dues; declutter spending"},
        "hi": {1: "कमाई का नया ज़रिया शुरू करें", 2: "बचत; उधार और जल्दबाज़ी के सौदे से बचें",
               3: "बेचना, प्रचार, स्किल से कमाई", 4: "बजट, बकाया चुकाना, कागज़ात",
               5: "बिना सोचे खर्च पर नज़र; विकल्प देखें", 6: "परिवार और घर के खर्च; पहले से योजना",
               7: "समीक्षा, सीखना, बड़े फ़ैसले नहीं", 8: "मेहनत का फल; अपना हक़ माँगें",
               9: "पुराने कर्ज़ और बकाया निपटाएँ; फ़ालतू खर्च घटाएँ"},
    },
}


def normalize_focus(value) -> str:
    return value if isinstance(value, str) and value in FOCUS else DEFAULT_FOCUS


def order_focus(order) -> str:
    payload = getattr(order, "partner_payload", None)
    return normalize_focus(payload.get("focus") if isinstance(payload, dict) else None)


def focus_title(focus: str, lang: str) -> str:
    return FOCUS[normalize_focus(focus)]["title"]["hi" if lang == "hi" else "en"]


def month_themes(focus: str, lang: str) -> dict:
    return MONTH_THEMES[FOCUS[normalize_focus(focus)]["months"]]["hi" if lang == "hi" else "en"]
