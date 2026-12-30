"""Owner's page for customer emails: unpaid-order reminder and review request.

Admin (admin_or_bridge_required):
  GET  /admin/api/customer-emails          status, people waiting for a review request, last emails
  POST /admin/api/customer-emails/test     {to}: sample of all emails to the owner's own address
  POST /admin/api/customer-emails/reviews  {order_ids}: send the review request (max 5 per call)
"""
from flask import Blueprint, jsonify, request

from extensions import db
from models import Order
from modules.customer_emails import service
from modules.customer_emails.models import CustomerEmail
from modules.reviews.review_tokens import review_links_enabled
from routes.routes_app_version import admin_or_bridge_required

routes_customer_emails = Blueprint("routes_customer_emails", __name__)

MAX_REVIEWS_PER_CALL = 5


def _bad(message: str):
    return jsonify({"error": "invalid_request", "message": message}), 400


@routes_customer_emails.route("/admin/api/customer-emails", methods=["GET"])
@admin_or_bridge_required
def customer_emails_status():
    log = (db.session.query(CustomerEmail, Order.name, Order.product)
           .join(Order, Order.id == CustomerEmail.order_id).order_by(CustomerEmail.id.desc()).limit(50).all())
    return jsonify({
        "reminder_on": service.reminders_enabled(),
        "review_links_ready": review_links_enabled(),
        "review_candidates": [
            {"order_id": o.id, "name": o.name, "email": o.email, "report": p.name, "language": o.language,
             "date": o.created_at.strftime("%d-%m-%Y") if o.created_at else ""}
            for o, p in service.review_candidates()],
        "log": [{"id": e.id, "kind": e.kind, "status": e.status, "error": e.error, "name": name, "product": product,
                 "created_at": e.created_at.isoformat() + "Z"} for e, name, product in log],
    })


@routes_customer_emails.route("/admin/api/customer-emails/test", methods=["POST"])
@admin_or_bridge_required
def customer_emails_test():
    to = (request.get_json(silent=True) or {}).get("to")
    if not service.valid_email(to):
        return _bad("Sahi email likho.")
    try:
        return jsonify({"sent": service.send_test_emails(to.strip())})
    except Exception as exc:
        return jsonify({"error": "send_failed", "message": f"Email nahi gaya: {type(exc).__name__}"}), 502


@routes_customer_emails.route("/admin/api/customer-emails/reviews", methods=["POST"])
@admin_or_bridge_required
def customer_emails_reviews():
    ids = (request.get_json(silent=True) or {}).get("order_ids")
    if not isinstance(ids, list) or not ids or len(ids) > MAX_REVIEWS_PER_CALL or any(type(i) is not int for i in ids):
        return _bad("Order chuno.")
    if not review_links_enabled():
        return _bad("Review link abhi set nahi hai (REVIEW_LINK_SECRET).")
    return jsonify(service.send_review_requests(ids))
