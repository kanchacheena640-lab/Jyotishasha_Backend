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
    # Rs499 / $12 quick call (owner decision 2026-12-18): 15-20 minutes with one of
    # the team's astrologers, exact slot booked and prepaid; no first-time limit.
    "consultation_quick_call": {"key": "jyotishasha-astrologers", "name": "Best Astrologers from Jyotishasha"},
    # Rs3999 for three sessions (owner decision 2026-12-31). The booked date is the first session;
    # "question" holds the life events the astrologer works from.
    "consultation_birth_time": {"key": "birth-time-rectification", "name": "Birth Time Rectification"},
}

RECTIFICATION_SLUG = "consultation_birth_time"

QUICK_CALL_SLUG = "consultation_quick_call"
QUICK_SLOT_MINUTES = 20          # one call = 15-20 minutes
QUICK_DAY_START = (10, 0)        # first slot 10:00 AM IST
QUICK_DAY_END = (20, 0)          # last slot ends 8:00 PM IST
QUICK_LEAD_MINUTES = 120         # same-day slots need 2 hours' notice
QUICK_MAX_DAYS_AHEAD = 30
QUICK_SLOT_CAPACITY = 1          # bookings per slot (raise when more astrologers take calls)
PENDING_HOLD_MINUTES = 15        # an unpaid checkout holds its slot this long

# IST time windows the customer can prefer; the admin confirms the exact time.
SLOTS = {
    "10-13": "10 AM - 1 PM",
    "13-16": "1 PM - 4 PM",
    "16-19": "4 PM - 7 PM",
    "19-21": "7 PM - 9 PM",
}


class ConsultationError(Exception):
    pass


def now_ist() -> datetime:
    return datetime.utcnow() + timedelta(hours=5, minutes=30)


def quick_slot_keys() -> list[str]:
    """Exact IST start times "HH:MM" of the quick-call grid."""
    keys, t = [], QUICK_DAY_START[0] * 60 + QUICK_DAY_START[1]
    end = QUICK_DAY_END[0] * 60 + QUICK_DAY_END[1]
    while t + QUICK_SLOT_MINUTES <= end:
        keys.append(f"{t // 60:02d}:{t % 60:02d}")
        t += QUICK_SLOT_MINUTES
    return keys


def _clock(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{(h - 1) % 12 + 1}:{m:02d} {'AM' if h < 12 else 'PM'}"


def quick_slot_label(key: str) -> str:
    h, m = (int(x) for x in key.split(":"))
    start = h * 60 + m
    return f"{_clock(start)} - {_clock(start + QUICK_SLOT_MINUTES)}"


def quick_slot_counts(day: date, ignore_order_id: int | None = None) -> Dict[str, int]:
    """How many paid (or recently started, still unpaid) quick calls hold each slot of `day`."""
    hold_after = datetime.utcnow() - timedelta(minutes=PENDING_HOLD_MINUTES)
    rows = Order.query.filter(
        Order.product == QUICK_CALL_SLUG,
        Order.created_at >= datetime.utcnow() - timedelta(days=QUICK_MAX_DAYS_AHEAD + 2),
    ).all()
    counts: Dict[str, int] = {}
    for o in rows:
        p = o.partner_payload if isinstance(o.partner_payload, dict) else {}
        if o.id == ignore_order_id or p.get("preferred_date") != day.isoformat():
            continue
        paid = (o.payment_status or "").upper() == "PAID"
        held = (o.payment_status or "").upper() in ("CREATED", "PAYMENT_PENDING") and (o.created_at or datetime.min) >= hold_after
        if paid or held:
            counts[p.get("slot")] = counts.get(p.get("slot"), 0) + 1
    return counts


def quick_slots_for(day: date, now: datetime | None = None) -> list[Dict[str, Any]]:
    """Every slot of `day` with whether it can still be booked."""
    now = now or now_ist()
    earliest = now + timedelta(minutes=QUICK_LEAD_MINUTES)
    in_range = now.date() <= day <= now.date() + timedelta(days=QUICK_MAX_DAYS_AHEAD)
    counts = quick_slot_counts(day) if in_range else {}
    out = []
    for key in quick_slot_keys():
        h, m = (int(x) for x in key.split(":"))
        start = datetime(day.year, day.month, day.day, h, m)
        ok = in_range and start >= earliest and counts.get(key, 0) < QUICK_SLOT_CAPACITY
        out.append({"key": key, "label": quick_slot_label(key), "available": ok})
    return out


def _validate_quick(payload: Dict[str, Any]) -> tuple[date, str]:
    now = now_ist()
    raw = payload.get("preferred_date")
    try:
        day = date.fromisoformat(raw) if isinstance(raw, str) and len(raw) == 10 else None
    except ValueError:
        day = None
    if day is None:
        raise ValueError("preferred_date must be a valid YYYY-MM-DD date.")
    if day < now.date() or day > now.date() + timedelta(days=QUICK_MAX_DAYS_AHEAD):
        raise ValueError(f"Please choose a date within the next {QUICK_MAX_DAYS_AHEAD} days.")
    slot = payload.get("slot")
    if slot not in quick_slot_keys():
        raise ValueError("Please choose a time slot.")
    match = next(s for s in quick_slots_for(day, now) if s["key"] == slot)
    if not match["available"]:
        raise ValueError("This time slot is no longer available. Please choose another slot.")
    return day, slot


def ddmmyyyy(iso: str | None) -> str:
    try:
        return date.fromisoformat(iso).strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return iso or ""


def validate_booking(slug: str, payload: Dict[str, Any], today: date | None = None) -> Dict[str, Any]:
    """Return the partner_payload to store, or raise ValueError with a customer-safe message."""
    if slug not in ASTROLOGERS:
        raise ValueError(f"Unknown consultation product: {slug!r}")
    if slug == QUICK_CALL_SLUG:
        preferred, slot = _validate_quick(payload)
        question = payload.get("question")
        question = question.strip() if isinstance(question, str) else ""
        if len(question) > QUESTION_MAX:
            raise ValueError(f"question must be at most {QUESTION_MAX} characters.")
        astro = ASTROLOGERS[slug]
        return {
            "kind": "consultation", "exact_slot": True,
            "astrologer": astro["key"], "astrologer_name": astro["name"],
            "preferred_date": preferred.isoformat(), "slot": slot, "question": question,
        }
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
        raise ValueError("Please write the big events of your life with their dates." if slug == RECTIFICATION_SLUG
                         else "Please write your question for the astrologer.")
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
        "slot": (quick_slot_label(p["slot"]) if p.get("exact_slot") and p.get("slot") in quick_slot_keys()
                 else SLOTS.get(p.get("slot"), p.get("slot"))),
        "question": p.get("question") or "-",
        "exact": bool(p.get("exact_slot")),
        "rectification": p.get("astrologer") == ASTROLOGERS[RECTIFICATION_SLUG]["key"],
    }


def _birth_line(order: Order) -> str:
    parts = [f"DOB {ddmmyyyy(order.dob)}"]
    if order.tob:
        parts.append(f"time {order.tob}")
    if order.pob:
        parts.append(f"place {order.pob}")
    return ", ".join(parts)


def _rectification_message(order: Order, b: Dict[str, Any], sym: str, amount: int) -> tuple[str, str]:
    if (order.language or "en") == "hi":
        return f"जन्म समय शुद्धि की बुकिंग मिली (ऑर्डर #{order.id})", (
            f"नमस्ते {order.name},\n\n"
            f"जन्म समय शुद्धि (3 सेशन) की आपकी बुकिंग और {sym}{amount} का भुगतान मिल गया है।\n\n"
            f"पहले सेशन की पसंदीदा तारीख: {b['preferred_date']}\nपसंदीदा समय: {b['slot']} (IST)\n\n"
            f"आपके जीवन की बड़ी घटनाएँ: {b['question']}\n\n"
            f"हमारी टीम 24 घंटे के भीतर कॉल या WhatsApp ({WHATSAPP_NUMBER}) पर पहले सेशन का समय पक्का करेगी।\n"
            f"कोई और घटना याद आए या समय बदलना हो तो WhatsApp करें: {WHATSAPP_LINK}\n\n"
            f"ऑर्डर आईडी: {order.id}\n\nधन्यवाद,\nटीम ज्योतिष आशा"
        )
    return f"Birth Time Rectification booked (Order #{order.id})", (
        f"Hello {order.name},\n\n"
        f"We have received your booking for Birth Time Rectification (3 sessions) and your payment of {sym}{amount}.\n\n"
        f"Preferred date of the first session: {b['preferred_date']}\nPreferred time: {b['slot']} (IST)\n\n"
        f"Your life events: {b['question']}\n\n"
        f"Our team will confirm the time of the first session by call or WhatsApp ({WHATSAPP_NUMBER}) within 24 hours.\n"
        f"If you remember another event or want another time, WhatsApp us at {WHATSAPP_LINK}\n\n"
        f"Order ID: {order.id}\n\nRegards,\nTeam Jyotishasha"
    )


def customer_message(order: Order) -> tuple[str, str]:
    b = booking_summary(order)
    amount = (order.amount_paise or 0) // 100
    usd = (getattr(order, "currency", None) or "INR").upper() == "USD"
    sym_hi, sym_en = ("$", "$") if usd else ("₹", "Rs ")
    if b["rectification"]:
        return _rectification_message(order, b, sym_hi if (order.language or "en") == "hi" else sym_en, amount)
    if (order.language or "en") == "hi":
        subject = f"परामर्श बुकिंग मिली: {b['astrologer']} (ऑर्डर #{order.id})"
        body = (
            f"नमस्ते {order.name},\n\n"
            f"{b['astrologer']} के साथ आपकी परामर्श बुकिंग और {sym_hi}{amount} का भुगतान मिल गया है।\n\n"
            + (f"आपका कॉल समय (बुक): {b['preferred_date']}, {b['slot']} (IST)\n"
               f"इस समय ज्योतिषी आपके नंबर {order.phone} पर कॉल करेंगे (15-20 मिनट)।\n\n"
               if b["exact"] else
               f"पसंदीदा तारीख: {b['preferred_date']}\nपसंदीदा समय: {b['slot']} (IST)\n")
            + f"आपका प्रश्न: {b['question']}\n\n"
            + (f"समय बदलना हो तो WhatsApp ({WHATSAPP_NUMBER}) करें। " if b["exact"] else
               f"हमारी टीम 24 घंटे के भीतर कॉल या WhatsApp ({WHATSAPP_NUMBER}) पर आपका सही समय कन्फर्म करेगी। ")
            + f"कोई बदलाव हो तो इसी नंबर पर WhatsApp करें: {WHATSAPP_LINK}\n\n"
            f"ऑर्डर आईडी: {order.id}\n\nधन्यवाद,\nटीम ज्योतिष आशा"
        )
    else:
        subject = f"Consultation booked with {b['astrologer']} (Order #{order.id})"
        body = (
            f"Hello {order.name},\n\n"
            f"We have received your consultation booking with {b['astrologer']} and your payment of {sym_en}{amount}.\n\n"
            + (f"Your booked call: {b['preferred_date']}, {b['slot']} (IST)\n"
               f"The astrologer will call you on {order.phone} at this time (15-20 minutes).\n\n"
               if b["exact"] else
               f"Preferred date: {b['preferred_date']}\nPreferred time: {b['slot']} (IST)\n")
            + f"Your question: {b['question']}\n\n"
            + ("" if b["exact"] else
               f"Our team will confirm the exact time by call or WhatsApp ({WHATSAPP_NUMBER}) within 24 hours. ")
            + f"To change anything, WhatsApp us at {WHATSAPP_LINK}\n\n"
            f"Order ID: {order.id}\n\nRegards,\nTeam Jyotishasha"
        )
    return subject, body


def admin_message(order: Order) -> tuple[str, str]:
    b = booking_summary(order)
    amount = (order.amount_paise or 0) // 100
    sym = "$" if (getattr(order, "currency", None) or "INR").upper() == "USD" else "Rs "
    subject = f"New consultation #{order.id}: {b['astrologer']} on {b['preferred_date']} {b['slot']}"
    body = (
        (f"New paid QUICK CALL ({sym}{amount}, 15-20 min). The slot below is booked: assign an astrologer to call the customer at this exact time.\n\n"
         if b["exact"] else
         f"New paid BIRTH TIME RECTIFICATION ({sym}{amount}, 3 sessions). Please confirm the time of the first session with the customer.\n\n"
         if b["rectification"] else
         f"New paid consultation ({sym}{amount}). Please confirm the time with the customer.\n\n")
        +
        f"Order: #{order.id}\nAstrologer: {b['astrologer']}\n"
        f"{'Booked slot' if b['exact'] else 'Preferred'}: {b['preferred_date']}, {b['slot']} IST\n\n"
        f"Customer: {order.name}\nPhone: {order.phone}\nEmail: {order.email}\n"
        f"Birth: {_birth_line(order)}\nLanguage: {order.language or 'en'}\n\n"
        f"{'Life events' if b['rectification'] else 'Question'}:\n{b['question']}\n"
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
