"""consultation_v1: a paid astrologer consultation booking.

The customer picks an astrologer, a preferred date and time window, and asks
a question; they pay through the shared report checkout (POST
/api/razorpay-order -> Razorpay -> POST /webhook). Nothing is generated: once
the Order is PAID this sends a confirmation email to the customer and a
booking notice to the admin inbox. The admin then confirms the exact time by
call/WhatsApp. report_stage "Ready" means both emails went out; "Failed"
means the customer email failed (the admin Resend button re-runs this).

Booking details live in Order.partner_payload (this product has no partner):
{"kind": "consultation", "astrologer", "astrologer_name", "preferred_date"
(YYYY-MM-DD), "slot", "question"}.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import Any, Dict

from extensions import db
from models import Order

CONSULTATION_GENERATOR = "consultation_v1"
WHATSAPP_NUMBER = "+91 91188 77495"
WHATSAPP_LINK = "https://wa.me/919118877495"
MAX_DAYS_AHEAD = 60
QUESTION_MAX = 1000

# report_slug -> astrologer. Prices live in report_products (migration c8e3f1a5b2d7).
ASTROLOGERS: Dict[str, Dict[str, str]] = {
    "consultation_shiksha_sharma": {"key": "shiksha-sharma", "name": "Shiksha Sharma"},
    "consultation_abhinav_dubey": {"key": "abhinav-dubey", "name": "Acharya Abhinav Dubey"},
    "consultation_mohini_bhardwaj": {"key": "mohini-bhardwaj", "name": "Mohini Bhardwaj"},
}

# IST time windows the customer can prefer; the admin confirms the exact time.
SLOTS = {
    "10-13": "10 AM - 1 PM",
    "13-16": "1 PM - 4 PM",
    "16-19": "4 PM - 7 PM",
    "19-21": "7 PM - 9 PM",
}


class ConsultationError(Exception):
    pass


def ddmmyyyy(iso: str | None) -> str:
    try:
        return date.fromisoformat(iso).strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return iso or ""


def validate_booking(slug: str, payload: Dict[str, Any], today: date | None = None) -> Dict[str, Any]:
    """Return the partner_payload to store, or raise ValueError with a customer-safe message."""
    if slug not in ASTROLOGERS:
        raise ValueError(f"Unknown consultation product: {slug!r}")
    today = today or (datetime.utcnow() + timedelta(hours=5, minutes=30)).date()  # IST
    raw = payload.get("preferred_date")
    try:
        preferred = date.fromisoformat(raw) if isinstance(raw, str) and len(raw) == 10 else None
    except ValueError:
        preferred = None
    if preferred is None:
        raise ValueError("preferred_date must be a valid YYYY-MM-DD date.")
    if preferred < today + timedelta(days=1):
        raise ValueError("Please choose a date from tomorrow onwards.")
    if preferred > today + timedelta(days=MAX_DAYS_AHEAD):
        raise ValueError(f"Please choose a date within the next {MAX_DAYS_AHEAD} days.")
    slot = payload.get("slot")
    if slot not in SLOTS:
        raise ValueError(f"slot must be one of: {', '.join(SLOTS)}.")
    question = payload.get("question")
    question = question.strip() if isinstance(question, str) else ""
    if not question:
        raise ValueError("Please write your question for the astrologer.")
    if len(question) > QUESTION_MAX:
        raise ValueError(f"question must be at most {QUESTION_MAX} characters.")
    astro = ASTROLOGERS[slug]
    return {
        "kind": "consultation",
        "astrologer": astro["key"],
        "astrologer_name": astro["name"],
        "preferred_date": preferred.isoformat(),
        "slot": slot,
        "question": question,
    }


def booking_summary(order: Order) -> Dict[str, Any] | None:
    """Admin-facing booking details, or None for a non-consultation order."""
    p = order.partner_payload if isinstance(order.partner_payload, dict) else None
    if not p or p.get("kind") != "consultation":
        return None
    return {
        "astrologer": p.get("astrologer_name"),
        "preferred_date": ddmmyyyy(p.get("preferred_date")),
        "slot": SLOTS.get(p.get("slot"), p.get("slot")),
        "question": p.get("question"),
    }


def _birth_line(order: Order) -> str:
    parts = [f"DOB {ddmmyyyy(order.dob)}"]
    if order.tob:
        parts.append(f"time {order.tob}")
    if order.pob:
        parts.append(f"place {order.pob}")
    return ", ".join(parts)


def customer_message(order: Order) -> tuple[str, str]:
    b = booking_summary(order)
    amount = (order.amount_paise or 0) // 100
    usd = (getattr(order, "currency", None) or "INR").upper() == "USD"
    sym_hi, sym_en = ("$", "$") if usd else ("₹", "Rs ")
    if (order.language or "en") == "hi":
        subject = f"परामर्श बुकिंग मिली: {b['astrologer']} (ऑर्डर #{order.id})"
        body = (
            f"नमस्ते {order.name},\n\n"
            f"{b['astrologer']} के साथ आपकी परामर्श बुकिंग और {sym_hi}{amount} का भुगतान मिल गया है।\n\n"
            f"पसंदीदा तारीख: {b['preferred_date']}\nपसंदीदा समय: {b['slot']} (IST)\n"
            f"आपका प्रश्न: {b['question']}\n\n"
            f"हमारी टीम 24 घंटे के भीतर कॉल या WhatsApp ({WHATSAPP_NUMBER}) पर आपका सही समय कन्फर्म करेगी। "
            f"कोई बदलाव हो तो इसी नंबर पर WhatsApp करें: {WHATSAPP_LINK}\n\n"
            f"ऑर्डर आईडी: {order.id}\n\nधन्यवाद,\nटीम ज्योतिष आशा"
        )
    else:
        subject = f"Consultation booked with {b['astrologer']} (Order #{order.id})"
        body = (
            f"Hello {order.name},\n\n"
            f"We have received your consultation booking with {b['astrologer']} and your payment of {sym_en}{amount}.\n\n"
            f"Preferred date: {b['preferred_date']}\nPreferred time: {b['slot']} (IST)\n"
            f"Your question: {b['question']}\n\n"
            f"Our team will confirm the exact time by call or WhatsApp ({WHATSAPP_NUMBER}) within 24 hours. "
            f"To change anything, WhatsApp us at {WHATSAPP_LINK}\n\n"
            f"Order ID: {order.id}\n\nRegards,\nTeam Jyotishasha"
        )
    return subject, body


def admin_message(order: Order) -> tuple[str, str]:
    b = booking_summary(order)
    amount = (order.amount_paise or 0) // 100
    sym = "$" if (getattr(order, "currency", None) or "INR").upper() == "USD" else "Rs "
    subject = f"New consultation #{order.id}: {b['astrologer']} on {b['preferred_date']} {b['slot']}"
    body = (
        f"New paid consultation ({sym}{amount}). Please confirm the time with the customer.\n\n"
        f"Order: #{order.id}\nAstrologer: {b['astrologer']}\n"
        f"Preferred: {b['preferred_date']}, {b['slot']} IST\n\n"
        f"Customer: {order.name}\nPhone: {order.phone}\nEmail: {order.email}\n"
        f"Birth: {_birth_line(order)}\nLanguage: {order.language or 'en'}\n\n"
        f"Question:\n{b['question']}\n"
    )
    return subject, body


def admin_recipient() -> str | None:
    return ((os.getenv("CONSULTATION_ADMIN_EMAIL") or "").strip()
            or (os.getenv("REPLY_TO") or "").strip()
            or (os.getenv("SENDER_EMAIL") or "").strip() or None)


def route_consultation_booking(order_id: int, send_fn=None) -> None:
    """Send the booking emails for a PAID consultation Order."""
    from email_utils import send_text_email
    from modules.payments.report_product_registry import ReportProduct

    send_fn = send_fn or send_text_email
    order = Order.query.get(order_id)
    if order is None:
        raise ConsultationError(f"Order {order_id} not found.")
    product = ReportProduct.query.get(order.product)
    if product is None or product.generator != CONSULTATION_GENERATOR or booking_summary(order) is None:
        raise ConsultationError(f"Order {order_id} is not a consultation booking; failing closed.")

    order.report_stage = "Processing"
    order.processing_started_at = datetime.utcnow()
    db.session.commit()

    # Admin notice first and best-effort: a failure here must not block the customer email.
    admin_to = admin_recipient()
    if admin_to:
        try:
            send_fn(admin_to, *admin_message(order))
        except Exception as exc:  # noqa: BLE001
            print(f"[CONSULTATION ADMIN EMAIL ERROR] order={order_id}: {exc}")

    order.email_last_attempt_at = datetime.utcnow()
    try:
        send_fn(order.email, *customer_message(order))
    except Exception as exc:  # noqa: BLE001
        order.email_status = "FAILED"
        order.email_error = str(exc)[:500]
        order.report_stage = "Failed"
        db.session.commit()
        raise
    order.email_status = "SENT"
    order.email_sent_at = datetime.utcnow()
    order.email_error = None
    order.report_stage = "Ready"
    db.session.commit()
