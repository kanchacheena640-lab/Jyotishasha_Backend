"""One row per customer email that is not a report delivery: the 1-hour unpaid
reminder and the one-time review request.

UNIQUE(order_id, kind) is the send lock: the row is written BEFORE the email
goes out, so two web workers (or a restart) can never send the same email
twice. No name, email address or birth detail is copied here.
"""
from datetime import datetime

from extensions import db

UNPAID_REMINDER, REVIEW_REQUEST = "unpaid_1h", "review_request"
SENDING, SENT, FAILED = "sending", "sent", "failed"


class CustomerEmail(db.Model):
    __tablename__ = "customer_emails"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    kind = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(10), nullable=False, default=SENDING)
    error = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("order_id", "kind", name="uq_customer_emails_order_kind"),)
