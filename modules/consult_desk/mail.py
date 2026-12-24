"""The consultation PDF by email to the client. Sent from memory: no file, database row or log with the address."""
from __future__ import annotations

import re

from email_utils import _build_message, _smtp_send

EMAIL_RE = re.compile(r"[^\s@,;:<>\"()\[\]\\\\]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
TEXT = {
    "hi": ("आपके ज्योतिष परामर्श का सारांश", "नमस्ते", " जी",
           "{date} के आपके ज्योतिष परामर्श का सारांश इस ईमेल के साथ PDF में है। इसमें आपकी कुंडली, आपके प्रश्न और उनके "
           "उत्तर, और दशा की तिथियाँ हैं।", "धन्यवाद,\nज्योतिष आशा\nhttps://www.jyotishasha.com/hi"),
    "hinglish": ("Aapke jyotish paramarsh ka saransh", "Namaste", " ji",
                 "{date} ke aapke jyotish paramarsh ka saransh is email ke saath PDF me hai. Isme aapki kundali, aapke "
                 "sawal aur unke jawab, aur dasha ki tithiyan hain.",
                 "Dhanyavaad,\nJyotishasha\nhttps://www.jyotishasha.com"),
    "en": ("Your astrology consultation summary", "Hello", "",
           "The summary of your astrology consultation on {date} is attached as a PDF. It has your charts, your "
           "questions with their answers, and your dasha dates.",
           "Thank you,\nJyotishasha\nhttps://www.jyotishasha.com"),
}


def valid_email(address: str) -> bool:
    return len(address) <= 254 and EMAIL_RE.fullmatch(address) is not None


def send_summary(to_email: str, name: str, language: str, date_dmy: str, pdf: bytes) -> None:
    """Raises on any failure, so the page never says an unsent email was sent."""
    subject, hello, honorific, text, sign = TEXT[language]
    greeting = f"{hello} {name}{honorific}," if name else f"{hello},"
    msg = _build_message(to_email, subject, "\n\n".join([greeting, text.format(date=date_dmy), sign]))
    msg.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"Jyotish-Consultation-{date_dmy}.pdf")
    _smtp_send(msg)
