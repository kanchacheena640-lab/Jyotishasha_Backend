"""The consultation PDF by email to the client. Sent from memory: no file, database row or log with the address."""
from __future__ import annotations

import os
import re
from email.utils import formataddr, make_msgid

from email_utils import GMAIL_SMTP_PORT, GMAIL_SMTP_SERVER, _build_message, _smtp_send
from modules.consult_desk.brand import EMAIL, SENDER_NAME, brand

EMAIL_RE = re.compile(r"[^\s@,;:<>\"()\[\]\\\\]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
TEXT = {
    "hi": ("आपकी निजी ज्योतिष मार्गदर्शिका", "नमस्ते", " जी",
           "{date} के ज्योतिष परामर्श की आपकी निजी ज्योतिष मार्गदर्शिका इस ईमेल के साथ PDF में है। इसमें कुंडली, आपके प्रश्न और "
           "उनके उत्तर, और दशा की तिथियाँ हैं।", "धन्यवाद,"),
    "hinglish": ("Aapki Personal Astro Guide", "Namaste", " ji",
                 "{date} ke jyotish paramarsh ki aapki Personal Astro Guide is email ke saath PDF me hai. Isme kundali, "
                 "aapke sawal aur unke jawab, aur dasha ki tithiyan hain.", "Dhanyavaad,"),
    "en": ("Your Personal Astro Guide", "Hello", "",
           "Your Personal Astro Guide from the consultation on {date} is attached as a PDF. It has the charts, your "
           "questions with their answers, and the dasha dates.", "Thank you,"),
}


def valid_email(address: str) -> bool:
    return len(address) <= 254 and EMAIL_RE.fullmatch(address) is not None


def _own_account() -> dict | None:
    """Login for Ravi's own Gmail, if its app password is set; otherwise the shared mail account sends."""
    password = (os.getenv("CONSULT_SENDER_PASSWORD") or "").strip()
    return {"host": GMAIL_SMTP_SERVER, "port": GMAIL_SMTP_PORT, "user": EMAIL, "password": password} if password else None


def send_summary(to_email: str, name: str, language: str, date_dmy: str, pdf: bytes) -> None:
    """Raises on any failure, so the page never says an unsent email was sent."""
    subject, hello, honorific, text, thanks = TEXT[language]
    b = brand(language)
    greeting = f"{hello} {name}{honorific}," if name else f"{hello},"
    sign = "\n".join([thanks, b["name"], f"{b['title']}, {b['office']}", b["phone"], b["website"]])
    send_as_ravi(to_email, subject, "\n\n".join([greeting, text.format(date=date_dmy), sign]),
                 pdf, f"Personal-Astro-Guide-{date_dmy}.pdf")


def send_as_ravi(to_email: str, subject: str, body: str, pdf: bytes | None = None, filename: str = "") -> None:
    """One email in Ravi's name, answered to his address. Raises on any failure."""
    msg = _build_message(to_email, subject, body)
    account = _own_account()
    sender = EMAIL if account else (os.getenv("SENDER_EMAIL") or "").strip()
    for header in ("From", "Reply-To", "Message-ID"):
        del msg[header]
    if sender:
        msg["From"] = formataddr((SENDER_NAME, sender))
    msg["Reply-To"] = formataddr((SENDER_NAME, EMAIL))
    msg["Message-ID"] = make_msgid(domain=sender.rpartition("@")[2] or None)
    if pdf is not None:
        msg.add_attachment(pdf, maintype="application", subtype="pdf", filename=filename)
    _smtp_send(msg, account)
