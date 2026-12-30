"""Words and links of the two customer emails. Pure functions, no sending."""
from __future__ import annotations

from urllib.parse import urlencode

SITE_URL = "https://www.jyotishasha.com"
SUPPORT_WHATSAPP = "https://wa.me/919118877495"

# Products bought somewhere other than a website report page (the app).
NO_WEB_PAGE = {"dasha_phase_report"}


def is_hindi(order) -> bool:
    return (order.language or "").lower().startswith("hi")


def report_page_path(product_slug: str, generator: str, hindi: bool) -> str | None:
    """The website page where this report is bought, or None (then no reminder is sent)."""
    lp = "/hi" if hindi else ""
    if product_slug in NO_WEB_PAGE:
        return None
    if generator in ("focused_v1", "focused_dual_v1"):
        return f"{lp}/reports/focused/{product_slug.replace('_', '-')}"
    if generator == "love_premium_v1":
        return f"{lp}/love/report/{product_slug}"
    if generator == "standard_v1":
        return f"/reports/{product_slug}"  # no /hi version of these pages
    return None  # calls (the time slot is gone) and numerology


def reminder_url(path: str) -> str:
    return SITE_URL + path + "?" + urlencode({"utm_source": "email", "utm_medium": "reminder", "utm_campaign": "unpaid_1h"})


def reminder_message(order, report_name: str, url: str) -> tuple[str, str]:
    if is_hindi(order):
        return (
            "आपकी रिपोर्ट का भुगतान पूरा नहीं हुआ",
            f"नमस्ते {order.name},\n\nआपने ज्योतिष आशा पर \"{report_name}\" के लिए जानकारी भरी थी, पर भुगतान पूरा नहीं हुआ।"
            f"\n\nरिपोर्ट चाहिए तो यहाँ से दोबारा शुरू करें:\n{url}"
            "\n\nअगर UPI या पेमेंट पेज नहीं खुला, तो यह लिंक Chrome में खोलकर देखें।"
            f"\n\nकोई दिक्कत हो तो इसी ईमेल का जवाब दें या WhatsApp करें:\n{SUPPORT_WHATSAPP}"
            "\n\nअगर पैसे कट गए हैं तो दोबारा भुगतान न करें, हमें बताएँ।"
            "\n\nइस ऑर्डर के लिए यह हमारा एक ही ईमेल है।\n\nधन्यवाद,\nटीम ज्योतिष आशा",
        )
    return (
        "Your report payment was not completed",
        f"Hello {order.name},\n\nYou filled in your details for the \"{report_name}\" on Jyotishasha, but the payment was not completed."
        f"\n\nIf you still want the report, you can start again here:\n{url}"
        "\n\nIf UPI or the payment page did not open, please open this link in Chrome."
        f"\n\nFor any problem, reply to this email or message us on WhatsApp:\n{SUPPORT_WHATSAPP}"
        "\n\nIf money was taken from your account, please do not pay again; tell us."
        "\n\nThis is the only email we will send about this order.\n\nRegards,\nTeam Jyotishasha",
    )


def review_message(order, report_name: str, invitation: str) -> tuple[str, str]:
    """`invitation` is report_delivery_service.review_invitation(order): the signed link in a paragraph of its
    own, which email_utils turns into stars and a button."""
    if is_hindi(order):
        return (
            "आपकी रिपोर्ट कैसी लगी?",
            f"नमस्ते {order.name},\n\nआपने हमसे \"{report_name}\" ली थी। आपको रिपोर्ट अच्छी लगी हो या कुछ कमी लगी हो, "
            "दोनों बातें हमारे काम की हैं। एक-दो लाइन में अपनी सच्ची राय लिख दीजिए।"
            f"{invitation}\n\nधन्यवाद,\nटीम ज्योतिष आशा",
        )
    return (
        "How was your Jyotishasha report?",
        f"Hello {order.name},\n\nYou bought the \"{report_name}\" from us. Whether you liked it or something was missing, "
        "both help us. Please write your honest opinion in a line or two."
        f"{invitation}\n\nThank you,\nTeam Jyotishasha",
    )
