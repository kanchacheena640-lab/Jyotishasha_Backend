"""Truthful, temporary-file delivery for generated paid-report PDFs."""

from __future__ import annotations

import os
import re
from datetime import datetime

from email_utils import send_email
from extensions import db
from models import Order
from modules.reviews.review_tokens import issue_review_token, review_links_enabled
from modules.lal_kitab.tracker_claim import attach_tracker_claim

SITE_URL = "https://www.jyotishasha.com"


def pdf_artifact_is_usable(pdf_path: str | None) -> bool:
    """Return True only for a readable, non-empty PDF artifact."""
    if not pdf_path or not os.path.isfile(pdf_path):
        return False
    try:
        with open(pdf_path, "rb") as artifact:
            return artifact.read(5) == b"%PDF-" and bool(artifact.read(1))
    except OSError:
        return False


def review_invitation(order: Order) -> str:
    """F10-P15: personal verified-buyer review link, or "" when review links are
    not configured (REVIEW_LINK_SECRET unset) -- the email is then unchanged.
    The token sits in the URL fragment so it never reaches server logs. email_utils turns this block into stars and a button
    in the HTML part, so the link must stay in a paragraph of its own."""
    if not review_links_enabled() or not order.id or not order.email:
        return ""
    is_hi = (order.language or "").lower().startswith("hi")
    link = f"{SITE_URL}{'/hi' if is_hi else ''}/review#t={issue_review_token(order.id, order.email)}"
    if is_hi:
        return f"\n\nआपको रिपोर्ट कैसी लगी? यहाँ अपनी राय लिखें:\n{link}"
    return f"\n\nHow was your report? Write a review here:\n{link}"


def report_display_name(order: Order) -> str:
    """Human product name ending in exactly one "Report": career_report ->
    "Career Report" (previously the subject read "Career Report Report")."""
    if order.product == "relationship_future_report":
        return "Love & Marriage Life Report"
    words = (order.product or "").replace("_", " ").replace("-", " ").split()
    if words and words[-1].lower() == "report":
        words = words[:-1]
    name = " ".join(words).title()
    return f"{name} Report" if name else "Astrology Report"


def attachment_filename(order: Order) -> str:
    """Neutral PDF name for the recipient: product only, never the customer's
    name or order id (the on-disk path contains the name)."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", report_display_name(order)).strip("-")
    return f"Jyotishasha-{slug}.pdf"


def delivery_message(order: Order) -> tuple[str, str]:
    invitation = review_invitation(order)
    if order.product == "relationship_future_report":
        return (
            f"Your {report_display_name(order)}",
            f"Hello {order.name},\n\nYour Love & Relationship report is ready.{invitation}",
        )
    if order.product == "baby_janam_kundali_report":
        return (
            "Your Baby Janam Kundali Report",
            f"Hello {order.name},\n\nCongratulations on your little one! Please find attached the Baby Janam Kundali report, with the birth chart, name letter, Gand Mool check and sanskar muhurat dates.{invitation}\n\nRegards,\nTeam Jyotishasha",
        )
    if order.product == "baby_delivery_date_report":
        return (
            "Your Best Baby Delivery Date & Time Report",
            f"Hello {order.name},\n\nPlease find attached your personalised Best Baby Delivery Date & Time report: your top 5 dates with time, a 90-day calendar and the dates to avoid. Your doctor's advice always comes first.{invitation}\n\nWishing you a safe and happy delivery,\nTeam Jyotishasha",
        )
    if order.product == "vehicle_purchase_muhurat_report":
        return (
            "Your Best Time to Buy a Vehicle Report",
            f"Hello {order.name},\n\nPlease find attached your personalised vehicle purchase muhurat report: your top 5 dates with the best time, a 60-day calendar and the dates to avoid, worked out from your own Kundali.{invitation}\n\nWishing you a happy and safe drive,\nTeam Jyotishasha",
        )
    if order.product == "property_purchase_muhurat_report":
        return (
            "Your Best Time to Buy Land or a Home Report",
            f"Hello {order.name},\n\nPlease find attached your personalised property muhurat report: your top 5 dates with time, a token-registry-possession plan, Kharmas and Panchak marked, and Bhoomi Pujan and Grah Pravesh dates, all from your own Kundali.{invitation}\n\nWishing you a happy new home,\nTeam Jyotishasha",
        )
    if order.product == "dasha_phase_report":
        if (order.language or "en") == "hi":
            return (
                "आपकी महादशा-अंतर्दशा रिपोर्ट",
                f"नमस्ते {order.name},\n\nआपकी व्यक्तिगत महादशा-अंतर्दशा रिपोर्ट इस ईमेल के साथ है। इसमें यह दौर आपके लिए क्या लाता है, जीवन के पाँच हिस्से, महीने दर महीने अच्छे दिन और सरल उपाय हैं।{invitation}\n\nधन्यवाद,\nटीम Jyotishasha",
            )
        return (
            "Your Mahadasha-Antardasha Report",
            f"Hello {order.name},\n\nPlease find attached your personal Mahadasha-Antardasha report: what this phase brings for you, five parts of life, good days month by month and simple remedies.{invitation}\n\nRegards,\nTeam Jyotishasha",
        )
    if order.product == "lal_kitab_varshphal_2027":
        return (
            "Your Lal Kitab Varshphal 2027 Report",
            f"Hello {order.name},\n\nPlease find attached your Lal Kitab Varshphal 2027 report, with your annual chart, this year's weak planets and your upay plan for the year.{invitation}\n\nRegards,\nTeam Jyotishasha",
        )
    if order.product == "lal_kitab_report":
        return (
            "Your Lal Kitab Kundli Report",
            f"Hello {order.name},\n\nPlease find attached your Lal Kitab Kundli report, with your Lal Kitab chart, rin (karmic debts) and personal upay plan.{invitation}\n\nRegards,\nTeam Jyotishasha",
        )
    if order.product == "couple_numerology_report":
        partner = ((order.partner_payload or {}).get("partner") or {}).get("name") or "your partner"
        return (
            "Your Couple Numerology Report",
            f"Hello {order.name},\n\nPlease find attached your Couple Numerology Report for you and {partner}, prepared from both dates of birth.{invitation}\n\nRegards,\nTeam Jyotishasha",
        )
    if order.product == "numerology_report":
        from modules.numerology_report.topics import focus_title, order_focus
        title = focus_title(order_focus(order), "en")
        return (
            f"Your {title}",
            f"Hello {order.name},\n\nPlease find attached your {title}, prepared from your date of birth.{invitation}\n\nRegards,\nTeam Jyotishasha",
        )
    return (
        f"Your {report_display_name(order)}",
        f"Hello {order.name},\n\nPlease find attached your personalized astrology report.{invitation}\n\nRegards,\nTeam Jyotishasha",
    )


def deliver_generated_report(order_id: int, pdf_path: str, *, send_email_fn=send_email) -> None:
    """Send one generated PDF and durably record the actual SMTP outcome.

    The file is temporary. On success the database pointer is cleared before
    best-effort cleanup, so a Ready/SENT order never advertises a dead path.
    On failure the path is retained when present, allowing an email-only retry.
    """
    order = Order.query.get(order_id)
    if order is None:
        raise RuntimeError(f"Order {order_id} not found during report delivery")

    attempt_at = datetime.utcnow()
    order.email_last_attempt_at = attempt_at
    db.session.commit()

    # Lal Kitab Upay: create this order's free tracker entitlement and (when enabled)
    # append the claim-code page. Best-effort; it can never block delivery.
    attach_tracker_claim(order, pdf_path)

    subject, body = delivery_message(order)
    try:
        send_email_fn(order.email, subject, body, pdf_path, attachment_filename=attachment_filename(order))
    except Exception as exc:
        db.session.rollback()
        failed_order = Order.query.get(order_id)
        if failed_order is not None:
            failed_order.email_status = "FAILED"
            failed_order.email_last_attempt_at = attempt_at
            failed_order.email_error = str(exc)[:500]
            db.session.commit()
        raise

    sent_order = Order.query.get(order_id)
    if sent_order is None:
        raise RuntimeError(f"Order {order_id} disappeared after report delivery")
    sent_order.email_status = "SENT"
    sent_order.email_last_attempt_at = attempt_at
    sent_order.email_sent_at = attempt_at
    sent_order.email_error = None
    if sent_order.pdf_url == pdf_path:
        sent_order.pdf_url = None
    db.session.commit()

    try:
        os.remove(pdf_path)
    except FileNotFoundError:
        pass
    except OSError:
        # Delivery is already confirmed and the DB no longer advertises this
        # temporary path. A cleanup failure must not falsify delivery state.
        pass
