"""Online payment for a call session on Ravi Om Joshi's own site (raviomjoshi.pages.dev).

The site's server calls the order route. The payments share this Razorpay account but are not report orders, so they
have no Order row: the booking travels in the Razorpay notes, and /webhook hands these payments to handle_captured(),
which emails the booking to Ravi and a confirmation to the client.
"""
from __future__ import annotations

import os
import threading

from flask import Blueprint, jsonify, request

from config.razorpay_config import razorpay_client
from modules.consult_desk.brand import EMAIL, brand
from modules.consult_desk.mail import send_as_ravi, valid_email

routes_astro_session = Blueprint("routes_astro_session", __name__)

SITE = "raviomjoshi"
# Same fees as src/config.json and src/text.mjs in the site's own repo. Smallest unit: paise and cents.
FEES = {("call45", "in"): (99900, "INR"), ("call60", "in"): (139900, "INR"),
        ("call45", "out"): (5900, "USD"), ("call60", "out"): (7900, "USD")}
REQUIRED = {"name": 80, "topic": 60, "date": 10, "time": 20, "whatsapp": 24, "email": 254}
OPTIONAL = {"dob": 10, "tob": 40, "pob": 120}
QUESTION_PART, QUESTION_PARTS = 250, 3  # Razorpay allows 256 characters in one note
CONFIRM = {
    "en": ("Your call with Ravi Om Joshi is booked",
           "Hello {name},\n\nThank you, I have received your payment of {amount}.\n\nTopic: {topic}\nDate: {date}\n"
           "Time: {time} (India time)\nPayment ID: {id}\n\nI will call you on WhatsApp at {whatsapp}. If that time is "
           "already taken, I will message you with the nearest one. Need to change something? Just reply to this email."),
    "hi": ("रवि ओम जोशी के साथ आपकी कॉल बुक हो गई है",
           "नमस्ते {name} जी,\n\nधन्यवाद, आपका {amount} का भुगतान मिल गया है।\n\nविषय: {topic}\nतारीख़: {date}\n"
           "समय: {time} (भारत का समय)\nभुगतान आईडी: {id}\n\nमैं आपको व्हाट्सऐप पर {whatsapp} पर कॉल करूँगा। वह समय पहले से "
           "भरा हो, तो सबसे पास का समय बता दूँगा। कुछ बदलना हो तो इसी ईमेल का जवाब दे दें।"),
}


@routes_astro_session.route("/api/astro-session/order", methods=["POST"])
def create_session_order():
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}

    def field(key, size):
        return str(data.get(key) or "").strip()[:size]

    fee = FEES.get((str(data.get("plan")), str(data.get("region"))))
    booking = {k: field(k, size) for k, size in REQUIRED.items()}
    if fee is None or not all(booking.values()) or not valid_email(booking["email"]):
        return jsonify({"error": "invalid_booking"}), 400
    booking.update({k: v for k, size in OPTIONAL.items() if (v := field(k, size))})
    question = field("question", QUESTION_PART * QUESTION_PARTS)
    for i in range(0, len(question), QUESTION_PART):
        booking[f"question{i // QUESTION_PART + 1}"] = question[i:i + QUESTION_PART]
    notes = {"site": SITE, "lang": "hi" if data.get("lang") == "hi" else "en", **booking}
    try:
        order = razorpay_client.order.create(
            {"amount": fee[0], "currency": fee[1], "payment_capture": 1, "notes": notes})
    except Exception as exc:
        print(f"[astro-session] Razorpay order failed: {type(exc).__name__}")
        return jsonify({"error": "order_failed"}), 502
    return jsonify({"order_id": order["id"], "amount": fee[0], "currency": fee[1],
                    "key": os.getenv("RAZORPAY_KEY_ID")}), 200


def handle_captured(payment: dict) -> bool:
    """For a payment without a report Order: True if it is a session on Ravi's site.

    Never raises. The caller has already checked Razorpay's webhook signature. The emails go out in the background,
    so that Razorpay gets its answer in time and does not send the payment again."""
    try:
        notes = (razorpay_client.order.fetch(payment.get("order_id")) or {}).get("notes")
    except Exception:
        notes = payment.get("notes")
    if not (isinstance(notes, dict) and notes.get("site") == SITE):
        return False
    threading.Thread(target=send_booking_emails, args=(payment, notes), daemon=True).start()
    return True


def send_booking_emails(payment: dict, notes: dict) -> None:
    sign = {"INR": "₹", "USD": "$"}.get(payment.get("currency"), f"{payment.get('currency')} ")
    amount = f"{sign}{(payment.get('amount') or 0) / 100:,.0f}"
    question = "".join(str(notes.get(f"question{i + 1}") or "") for i in range(QUESTION_PARTS))
    name = " ".join(str(notes.get("name") or "").split())
    rows = [("Name", name), ("Topic", notes.get("topic")), ("Date", notes.get("date")),
            ("Time (India)", notes.get("time")), ("WhatsApp", notes.get("whatsapp")), ("Email", notes.get("email")),
            ("Birth date", notes.get("dob")), ("Birth time", notes.get("tob")), ("Birth place", notes.get("pob")),
            ("Question", question), ("Paid", amount), ("Payment ID", payment.get("id"))]
    _send(EMAIL, f"New booking, paid {amount}: {name}", "\n".join(f"{k}: {v}" for k, v in rows if v), "owner")

    client = str(notes.get("email") or "")
    if not valid_email(client):
        return
    lang = "hi" if notes.get("lang") == "hi" else "en"
    subject, body = CONFIRM[lang]
    b = brand(lang)
    fields = {k: str(notes.get(k) or "") for k in ("topic", "date", "time", "whatsapp")}
    body = body.format(name=name, amount=amount, id=payment.get("id"), **fields)
    _send(client, subject, "\n\n".join([body, "\n".join([b["name"], b["title"], b["phone"], b["website"]])]), "client")


def _send(to: str, subject: str, body: str, who: str) -> None:
    try:
        send_as_ravi(to, subject, body)
    except Exception as exc:
        print(f"[astro-session] {who} email failed: {type(exc).__name__}")
