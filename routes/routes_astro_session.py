"""Online payment for a call session on Ravi Om Joshi's own site (raviomjoshi.pages.dev).

The site's server calls the order route. The payments share this Razorpay account but are not report orders, so they
have no Order row: the booking travels in the Razorpay notes, and /webhook hands these payments to handle_captured().
"""
from __future__ import annotations

import os

from flask import Blueprint, jsonify, request

from config.razorpay_config import razorpay_client
from email_utils import send_text_email
from modules.consult_desk.brand import EMAIL

routes_astro_session = Blueprint("routes_astro_session", __name__)

SITE = "raviomjoshi"
# Same fees as src/config.json and src/text.mjs in the site's own repo. Smallest unit: paise and cents.
FEES = {("call45", "in"): (99900, "INR"), ("call60", "in"): (139900, "INR"),
        ("call45", "out"): (5900, "USD"), ("call60", "out"): (7900, "USD")}
FIELDS = {"name": 80, "topic": 60, "date": 10, "time": 20}


@routes_astro_session.route("/api/astro-session/order", methods=["POST"])
def create_session_order():
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    fee = FEES.get((str(data.get("plan")), str(data.get("region"))))
    booking = {k: str(data.get(k) or "").strip()[:size] for k, size in FIELDS.items()}
    if fee is None or not all(booking.values()):
        return jsonify({"error": "invalid_booking"}), 400
    notes = {"site": SITE, **booking}
    try:
        order = razorpay_client.order.create(
            {"amount": fee[0], "currency": fee[1], "payment_capture": 1, "notes": notes})
    except Exception as exc:
        print(f"[astro-session] Razorpay order failed: {type(exc).__name__}")
        return jsonify({"error": "order_failed"}), 502
    return jsonify({"order_id": order["id"], "amount": fee[0], "currency": fee[1],
                    "key": os.getenv("RAZORPAY_KEY_ID"), "notes": notes}), 200


def handle_captured(payment: dict) -> bool:
    """For a payment without a report Order: True if it is a session on Ravi's site (he then gets an email).

    Never raises. The caller has already checked Razorpay's webhook signature."""
    notes = payment.get("notes")
    if not (isinstance(notes, dict) and notes.get("site")):
        try:
            notes = (razorpay_client.order.fetch(payment.get("order_id")) or {}).get("notes")
        except Exception:
            notes = None
    if not (isinstance(notes, dict) and notes.get("site") == SITE):
        return False
    amount = f"{payment.get('currency')} {(payment.get('amount') or 0) / 100:,.2f}"
    lines = ["A call session is booked and paid.", "",
             *[f"{k.capitalize()}: {notes.get(k, '')}" for k in FIELDS],
             f"Paid: {amount}", f"Phone: {payment.get('contact') or ''}", f"Email: {payment.get('email') or ''}",
             f"Payment ID: {payment.get('id')}", "", "The time is India time. Confirm it with the client on WhatsApp."]
    try:
        send_text_email(EMAIL, f"Paid call session: {' '.join(str(notes.get('name', '')).split())}", "\n".join(lines))
    except Exception as exc:
        print(f"[astro-session] owner email failed: {type(exc).__name__}")
    return True
