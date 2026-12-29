import html
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from dotenv import load_dotenv
load_dotenv()

# -------------------
# Email Configuration
# -------------------
# Two transports, chosen from the environment at send time:
#
#   * SMTP relay (Brevo): used when SMTP_HOST, SMTP_USER and SMTP_PASSWORD are
#     all set. Logs in with SMTP_USER/SMTP_PASSWORD (the Brevo SMTP login and
#     SMTP key -- not an API key) and sends From SENDER_EMAIL, which must be a
#     sender on the authenticated domain (reports@jyotishasha.com).
#   * Gmail (fallback, the original behaviour): used when none of the three
#     relay variables is set. Logs in with SENDER_EMAIL/SENDER_PASSWORD (a
#     Gmail App Password) and sends From SENDER_EMAIL.
#
# A partially configured relay raises instead of silently switching transport.
# Credentials are never logged or included in raised messages.
GMAIL_SMTP_SERVER = "smtp.gmail.com"
GMAIL_SMTP_PORT = 587
SMTP_TIMEOUT_SECONDS = 30
DEFAULT_SENDER_NAME = "Jyotishasha Pvt. Ltd."
DEFAULT_ATTACHMENT_FILENAME = "Jyotishasha-Report.pdf"

_RELAY_VARS = ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD")
_URL_RE = re.compile(r"https://[^\s<>\"']+")
# The buyer's personal review link (report_delivery_service.review_invitation).
_REVIEW_URL_RE = re.compile(r"https://www\.jyotishasha\.com(/hi)?/review#t=[^\s<>\"'&]+")
_REVIEW_TEXT = {
    "en": {
        "brand": "Jyotishasha", "title": "How was your report?",
        "hint": "Tap a star to rate it. Your review helps other people too.",
        "button": "Write a review", "star": "{n} out of 5 stars",
        "footer": "You received this email because you ordered a report on jyotishasha.com.", "help": "Need help?",
    },
    "hi": {
        "brand": "ज्योतिष आशा", "title": "आपको रिपोर्ट कैसी लगी?",
        "hint": "स्टार पर टैप करके बताइए। आपकी राय से दूसरे लोगों को भी मदद मिलती है।",
        "button": "अपनी राय लिखें", "star": "5 में से {n} स्टार",
        "footer": "यह ईमेल आपको इसलिए मिला क्योंकि आपने jyotishasha.com से रिपोर्ट ली है।", "help": "मदद चाहिए?",
    },
}


def _tls_context():
    """Certificate- and hostname-verifying TLS context for STARTTLS.
    smtplib's own default context verifies nothing (CERT_NONE), which would
    let an impersonating server capture the SMTP login. Uses certifi's CA
    bundle (pinned in requirements.txt, already used by requests on Render),
    falling back to the system store."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _text_cte(text):
    """Never let a text part go out as raw 8bit: smtplib does not declare
    BODY=8BITMIME, and an in-transit 8bit->7bit conversion would break the
    DKIM body hash that DMARC alignment depends on. Non-ASCII -> base64
    (what MIMEText produced before); ASCII -> the library's 7bit/QP choice."""
    return None if text.isascii() else "base64"


def smtp_settings():
    """Resolve the active transport from the environment. Returns a dict with
    transport/host/port/user/password/sender_email/sender_name/reply_to."""
    present = {name: bool((os.getenv(name) or "").strip()) for name in _RELAY_VARS}
    sender_email = (os.getenv("SENDER_EMAIL") or "").strip()
    common = {
        "sender_email": sender_email,
        "sender_name": (os.getenv("SENDER_NAME") or "").strip() or DEFAULT_SENDER_NAME,
        "reply_to": (os.getenv("REPLY_TO") or "").strip() or None,
    }
    if all(present.values()):
        port_raw = (os.getenv("SMTP_PORT") or "").strip() or "587"
        try:
            port = int(port_raw)
        except ValueError:
            raise ValueError("SMTP_PORT must be a number") from None
        return {
            "transport": "smtp-relay",
            "host": os.getenv("SMTP_HOST").strip(),
            "port": port,
            "user": os.getenv("SMTP_USER").strip(),
            "password": os.getenv("SMTP_PASSWORD").strip(),
            **common,
        }
    if any(present.values()):
        missing = ", ".join(name for name, ok in present.items() if not ok)
        raise ValueError(f"SMTP relay is partially configured; missing: {missing}")
    return {
        "transport": "gmail",
        "host": GMAIL_SMTP_SERVER,
        "port": GMAIL_SMTP_PORT,
        "user": sender_email,
        "password": os.getenv("SENDER_PASSWORD"),
        **common,
    }


def _paragraphs_html(blocks, style=""):
    """Escaped paragraphs, line breaks, and bare https URLs as links whose
    visible text is the URL itself."""
    paragraphs = []
    for block in blocks:
        parts, last = [], 0
        for match in _URL_RE.finditer(block):
            parts.append(html.escape(block[last:match.start()]))
            url = html.escape(match.group(0))
            parts.append(f'<a href="{url}">{url}</a>')
            last = match.end()
        parts.append(html.escape(block[last:]))
        paragraphs.append(f"<p{style}>" + "".join(parts).replace("\n", "<br>\n") + "</p>")
    return "\n".join(paragraphs)


def _report_html(blocks, review_url, lang):
    """Branded report email: the message, then a review card with five stars
    and a button in place of the long signed link (which stays readable in the
    plain-text part). `&r=N` only preselects the stars on the review form.
    Tables + inline styles, no images: what Gmail and Outlook render reliably."""
    text = _REVIEW_TEXT[lang]
    url = html.escape(review_url)
    stars = "".join(
        f'<a href="{url}&amp;r={n}" title="{text["star"].format(n=n)}" aria-label="{text["star"].format(n=n)}" '
        'style="display:inline-block;padding:0 5px;font-size:38px;line-height:46px;color:#f5a623;'
        'text-decoration:none;">&#9733;</a>\n'
        for n in range(1, 6)
    )
    message = _paragraphs_html(blocks, ' style="margin:0 0 16px;"')
    return f"""<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;padding:0;background-color:#f4f2f8;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f4f2f8;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;background-color:#ffffff;border-radius:12px;font-family:Arial,sans-serif;">
<tr><td align="center" bgcolor="#0f0c29" style="padding:20px 24px;border-radius:12px 12px 0 0;font-size:22px;font-weight:bold;color:#fbbf24;">{text["brand"]}</td></tr>
<tr><td style="padding:28px 28px 8px;font-size:16px;line-height:1.6;color:#222222;">
{message}
</td></tr>
<tr><td style="padding:4px 28px 28px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#faf8ff;border:1px solid #e5def5;border-radius:10px;">
<tr><td align="center" style="padding:22px 16px 24px;">
<div style="font-size:19px;font-weight:bold;color:#1f1147;">{text["title"]}</div>
<div style="padding:6px 0 10px;font-size:14px;line-height:1.5;color:#5b5470;">{text["hint"]}</div>
<div style="padding-bottom:16px;white-space:nowrap;">
{stars}</div>
<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td align="center" bgcolor="#4c1d95" style="border-radius:8px;">
<a href="{url}" style="display:inline-block;padding:13px 30px;font-size:16px;font-weight:bold;color:#ffffff;text-decoration:none;">{text["button"]}</a>
</td></tr></table>
</td></tr></table>
</td></tr>
<tr><td align="center" style="padding:16px 28px 22px;border-top:1px solid #eeeaf6;font-size:12px;line-height:1.6;color:#77718a;">
{text["footer"]}<br>
{text["help"]} <a href="mailto:support@jyotishasha.com" style="color:#4c1d95;">support@jyotishasha.com</a>
</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def _html_body(body):
    """HTML twin of the plain-text body. A report email carrying the buyer's
    review link gets the branded layout; every other email (consultations,
    Ravi Om Joshi's own practice, admin notices) stays simple and unbranded."""
    blocks = re.split(r"\n\s*\n", body.strip())
    review = _REVIEW_URL_RE.search(body)
    if review:
        message = [block for block in blocks if review.group(0) not in block]
        return _report_html(message, review.group(0), "hi" if review.group(1) else "en")
    return (
        '<!DOCTYPE html>\n<html><head><meta charset="utf-8"></head>\n'
        '<body style="font-family: Arial, sans-serif; font-size: 15px; line-height: 1.5; color: #222222;">\n'
        + _paragraphs_html(blocks)
        + "\n</body></html>\n"
    )


def _build_message(to_email, subject, body):
    """multipart/alternative(plain, html) with the configured From/Reply-To.
    (An unset SENDER_EMAIL leaves From empty, as before; the SMTP server
    then rejects the send and the caller records FAILED.)"""
    settings = smtp_settings()
    sender_email = settings["sender_email"]
    sender_domain = sender_email.rpartition("@")[2] or None
    msg = EmailMessage()
    if sender_email:
        msg["From"] = formataddr((settings["sender_name"], sender_email))
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain=sender_domain)
    if settings["reply_to"]:
        msg["Reply-To"] = settings["reply_to"]
    html_body = _html_body(body)
    msg.set_content(body, cte=_text_cte(body))
    msg.add_alternative(html_body, subtype="html", cte=_text_cte(html_body))
    return msg


def _smtp_send(msg, settings=None):
    """Send -- any exception from connect/starttls/login/send propagates
    to the caller unchanged. After the message is accepted, a failure to
    close the session politely is ignored so it cannot mark a delivered
    email FAILED (which would invite a duplicate resend). Returns settings.
    `settings` (host/port/user/password) replaces the configured account."""
    settings = settings or smtp_settings()
    server = smtplib.SMTP(settings["host"], settings["port"], timeout=SMTP_TIMEOUT_SECONDS)
    try:
        server.starttls(context=_tls_context())
        server.login(settings["user"], settings["password"])
        server.send_message(msg)
    except Exception:
        try:
            server.close()
        except Exception:
            pass
        raise
    try:
        server.quit()
    except Exception:
        pass
    return settings


def send_text_email(to_email, subject, body):
    """Plain + HTML email with NO attachment (consultation booking
    confirmations and admin notices). Raises on any SMTP failure, like
    send_email()."""
    _smtp_send(_build_message(to_email, subject, body))
    print(f"Email sent successfully to {to_email} (no attachment)")


# -------------------
# Email Sender
# -------------------
def send_email(to_email, subject, body, pdf_path, attachment_filename=None):
    """
    Task 17B -- CONTRACT CHANGE: this function no longer swallows a send
    failure. Before this task, every exception here (auth failure,
    connection refused, timeout, quota exceeded, ...) was caught and only
    print()ed, so the caller could never tell a successful send apart from
    a silently failed one -- the root cause of the report-email
    observability gap (Task 17A). Now: returns normally on a successful
    send (unchanged); RAISES the original exception on any failure, so
    the caller (tasks.py) can durably record the outcome. Never logs
    SMTP credentials -- only the recipient, transport and attachment path on
    success, and the caller decides what (bounded, sanitized) failure detail
    is worth persisting.

    attachment_filename: the name the recipient sees for the PDF. Defaults to
    a neutral name; the on-disk path (which contains the customer's name) is
    never used as the attachment name.
    """
    # A paid-report email is never valid without its PDF. Validate the
    # complete attachment before opening an SMTP connection so a missing,
    # unreadable, empty, or non-PDF artifact cannot become a successful
    # attachment-free delivery.
    if not pdf_path or not os.path.isfile(pdf_path):
        raise FileNotFoundError(f"Report PDF is missing: {pdf_path!r}")
    try:
        with open(pdf_path, "rb") as attachment:
            pdf_bytes = attachment.read()
    except OSError as exc:
        raise OSError(f"Report PDF is unreadable: {pdf_path!r}") from exc
    if not pdf_bytes:
        raise ValueError(f"Report PDF is empty: {pdf_path!r}")
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError(f"Report artifact is not a valid PDF: {pdf_path!r}")

    msg = _build_message(to_email, subject, body)

    # Attach the already-validated bytes. There is no attachment-free path.
    msg.add_attachment(
        pdf_bytes, maintype="application", subtype="pdf",
        filename=attachment_filename or DEFAULT_ATTACHMENT_FILENAME,
    )
    settings = _smtp_send(msg)

    print(f"Email sent successfully to {to_email} via {settings['transport']} with attachment {pdf_path}")

# -------------------
if __name__ == "__main__":
    send_email(
        to_email="test_receiver@gmail.com",  # <-- TEST EMAIL
        subject="Test Astrology Report",
        body="Here is your astrology report.",
        pdf_path="report.pdf"
    )
