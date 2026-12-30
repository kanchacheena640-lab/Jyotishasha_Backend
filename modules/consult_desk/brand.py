"""Whose name the client sees. The consultations are Ravi Om Joshi's own practice, so the PDF and the email carry
only these details (owner's decision, 26-12-2026)."""

EMAIL = "jraviom@gmail.com"
PHONE = "+91 95551 07203"
WEBSITE = "https://raviomjoshi.pages.dev"
SENDER_NAME = "Ravi Om Joshi"
BRAND = {
    "hi": {"name": "रवि ओम जोशी", "title": "एस्ट्रो काउंसलर", "office": "जोशीज़ एस्ट्रो काउंसलिंग",
           "guide": "निजी ज्योतिष मार्गदर्शिका",
           "address": "5/154, दूसरी मंज़िल, विकास खंड 5, गोमती नगर, लखनऊ 226010", "website": WEBSITE + "/hi"},
    "en": {"name": "Ravi Om Joshi", "title": "Astro Counsellor", "office": "Joshi's Astro Counselling",
           "guide": "Personal Astro Guide",
           "address": "5/154, 2nd Floor, Vikas Khand 5, Gomti Nagar, Lucknow 226010", "website": WEBSITE},
}


def brand(language: str) -> dict:
    return {**BRAND["hi" if language == "hi" else "en"], "phone": PHONE, "email": EMAIL}
