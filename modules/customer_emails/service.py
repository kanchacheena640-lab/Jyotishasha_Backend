"""Unpaid-order reminder (1 hour after a report checkout that was not paid) and
the one-time review request to past buyers.

Reminder: OFF until CHECKOUT_REMINDER_ENABLED=true. A small background loop in
each web worker looks every 10 minutes for orders 1 to 24 hours old. Nothing is
sent when the person paid in the meantime (our record or Razorpay's own), and a
person gets at most one reminder in 7 days, however many times they tried.

Review request: only when the owner presses send on /admin/customer-emails.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Order
from modules.customer_emails.content import (
    report_page_path, reminder_message, reminder_url, review_message, is_hindi,
)
from modules.customer_emails.hindi_names import HINDI_REPORT_NAMES
from modules.customer_emails.models import (
    FAILED, REVIEW_REQUEST, SENDING, SENT, UNPAID_REMINDER, CustomerEmail,
)
from modules.payments.report_product_registry import ReportProduct

_logger = logging.getLogger(__name__)

WAIT = timedelta(hours=1)
MAX_AGE = timedelta(hours=24)
ONE_PER_PERSON = timedelta(days=7)
CHECK_EVERY_SECONDS = 600
MAX_PER_RUN = 20


def reminders_enabled() -> bool:
    return (os.getenv("CHECKOUT_REMINDER_ENABLED") or "").strip().lower() == "true"


def ignored_emails() -> set[str]:
    """The owner's own test addresses (comma separated in Render), never mailed."""
    return {e.strip().lower() for e in (os.getenv("INTERNAL_TEST_EMAILS") or "").split(",") if e.strip()}


def _report_name(order: Order, product: ReportProduct) -> str:
    if is_hindi(order):
        if order.product in HINDI_REPORT_NAMES:
            return HINDI_REPORT_NAMES[order.product]
        if (product.generator or "").startswith("focused"):
            from modules.focused_reports.prompt_specs import PROMPT_SPECS
            spec = PROMPT_SPECS.get(order.product)
            if spec:
                return spec.title.hi
    return product.name


# ------------------------------------------------------------ unpaid reminder
def due_unpaid_orders(now: datetime | None = None) -> list[Order]:
    """Newest first, one per person. orders.created_at is the server's local time (datetime.now)."""
    now = now or datetime.now()
    rows = (
        Order.query.outerjoin(
            CustomerEmail, (CustomerEmail.order_id == Order.id) & (CustomerEmail.kind == UNPAID_REMINDER))
        .filter(
            Order.payment_status == "PAYMENT_PENDING", Order.razorpay_order_id.isnot(None),
            Order.created_at <= now - WAIT, Order.created_at >= now - MAX_AGE, CustomerEmail.id.is_(None),
        ).order_by(Order.id.desc()).all()
    )
    # Someone who tried again within the last hour may still be paying: wait.
    trying_now = {(e or "").strip().lower() for (e,) in db.session.query(Order.email).filter(Order.created_at > now - WAIT)}
    skip, seen, due = ignored_emails() | trying_now, set(), []
    for order in rows:
        email = (order.email or "").strip().lower()
        if not email or email in skip or email in seen:
            continue
        seen.add(email)
        if _bought_since(email, order.created_at) or _reminded_recently(email):
            continue
        due.append(order)
    return due


def _bought_since(email: str, since: datetime) -> bool:
    """Paid for any report around or after this attempt: no reminder."""
    return db.session.query(Order.id).filter(
        func.lower(func.trim(Order.email)) == email, Order.status == "PAID",
        Order.created_at >= since - timedelta(hours=24)).first() is not None


def _reminded_recently(email: str) -> bool:
    return db.session.query(CustomerEmail.id).join(Order, Order.id == CustomerEmail.order_id).filter(
        func.lower(func.trim(Order.email)) == email, CustomerEmail.kind == UNPAID_REMINDER,
        CustomerEmail.created_at > datetime.utcnow() - ONE_PER_PERSON).first() is not None


def _razorpay_unpaid(order: Order) -> bool:
    """True only when Razorpay itself says that no money came in for this order."""
    from config.razorpay_config import razorpay_client
    remote = razorpay_client.order.fetch(order.razorpay_order_id)
    return remote.get("status") in ("created", "attempted") and not remote.get("amount_paid")


def _claim(order_id: int, kind: str) -> CustomerEmail | None:
    row = CustomerEmail(order_id=order_id, kind=kind, status=SENDING)
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError:  # another worker has it
        db.session.rollback()
        return None
    return row


def _deliver(row: CustomerEmail, to: str, subject: str, body: str) -> bool:
    from email_utils import send_text_email
    try:
        send_text_email(to, subject, body)
        row.status = SENT
    except Exception as exc:
        row.status, row.error = FAILED, f"{type(exc).__name__}: {exc}"[:300]
        _logger.warning("[customer-emails] order %s %s not sent: %s", row.order_id, row.kind, row.error)
    db.session.commit()
    return row.status == SENT


def send_due_reminders() -> int:
    sent = 0
    for order in due_unpaid_orders()[:MAX_PER_RUN]:
        product = db.session.get(ReportProduct, order.product)
        path = report_page_path(order.product, product.generator, is_hindi(order)) if product and product.active else None
        if not path:
            continue
        try:
            if not _razorpay_unpaid(order):
                _logger.warning("[customer-emails] order %s looks paid at Razorpay but is not marked paid here", order.id)
                continue
        except Exception as exc:  # cannot check: stay silent, the next run tries again
            _logger.warning("[customer-emails] Razorpay check failed for order %s: %s", order.id, type(exc).__name__)
            continue
        row = _claim(order.id, UNPAID_REMINDER)
        if row is None:
            continue
        subject, body = reminder_message(order, _report_name(order, product), reminder_url(path))
        sent += _deliver(row, order.email.strip(), subject, body)
    return sent


_loop_started = False


def start_reminder_loop(app) -> None:
    """Called once per web worker process on its first request (a thread does not survive gunicorn's fork)."""
    global _loop_started
    if _loop_started or not reminders_enabled():
        return
    _loop_started = True

    def run():
        while True:
            with app.app_context():
                try:
                    send_due_reminders()
                except Exception:
                    db.session.rollback()
                    _logger.exception("[customer-emails] reminder run failed")
                finally:
                    db.session.remove()
            time.sleep(CHECK_EVERY_SECONDS)

    threading.Thread(target=run, name="checkout-reminders", daemon=True).start()


# ------------------------------------------------------------- review request
def review_candidates() -> list[tuple[Order, ReportProduct]]:
    """Buyers with a delivered report and no review on any order: their latest order, once per person."""
    from modules.reviews.models import ReportReview
    rows = (
        db.session.query(Order, ReportProduct).join(ReportProduct, ReportProduct.report_slug == Order.product)
        .filter(Order.payment_status == "PAID", Order.report_stage == "Ready", Order.email_status == "SENT",
                Order.amount_paise > 0)
        .order_by(Order.id.desc()).all()
    )
    key = func.lower(func.trim(Order.email))
    done = {e for (e,) in db.session.query(key).join(ReportReview, ReportReview.order_id == Order.id)}
    done |= {e for (e,) in db.session.query(key).join(CustomerEmail, CustomerEmail.order_id == Order.id)
             .filter(CustomerEmail.kind == REVIEW_REQUEST)}
    done |= ignored_emails()
    out = []
    for order, product in rows:
        email = order.email.strip().lower()
        if email not in done:
            done.add(email)
            out.append((order, product))
    return out


def send_review_requests(order_ids: list[int]) -> dict:
    from modules.payments.report_delivery_service import review_invitation
    wanted, sent, failed = set(order_ids), 0, 0
    for order, product in review_candidates():
        if order.id not in wanted:
            continue
        invitation = review_invitation(order)
        if not invitation:
            raise RuntimeError("Review links are not set up (REVIEW_LINK_SECRET).")
        row = _claim(order.id, REVIEW_REQUEST)
        if row is None:
            continue
        if _deliver(row, order.email.strip(), *review_message(order, _report_name(order, product), invitation)):
            sent += 1
        else:
            failed += 1
    return {"sent": sent, "failed": failed}


# ----------------------------------------------------------------- test email
def send_test_emails(to: str) -> int:
    """Both emails in Hindi and English to the owner's own address, with a made-up order and no working review link."""
    from types import SimpleNamespace
    from email_utils import send_text_email
    count = 0
    for lang, name, report in (("hi", "रवि", "प्रमोशन रिपोर्ट"), ("en", "Ravi", "Promotion Report")):
        order = SimpleNamespace(name=name, language=lang)
        path = report_page_path("promotion_timing", "focused_v1", lang == "hi")
        lp = "/hi" if lang == "hi" else ""
        ask = "यहाँ अपनी राय लिखें:" if lang == "hi" else "Write your review here:"
        invitation = f"\n\n{ask}\nhttps://www.jyotishasha.com{lp}/review#t=test"
        for subject, body in (reminder_message(order, report, reminder_url(path)), review_message(order, report, invitation)):
            send_text_email(to, f"[TEST] {subject}", body)
            count += 1
    return count


_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")


def valid_email(value) -> bool:
    return isinstance(value, str) and len(value) <= 120 and bool(_EMAIL.match(value.strip()))
