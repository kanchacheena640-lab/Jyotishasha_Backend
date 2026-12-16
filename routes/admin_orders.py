# routes/admin_orders.py

from flask import Blueprint, jsonify
from extensions import db
from models import Order
from modules.payments.customer_orders import customer_order_filter
from modules.payments.reconciliation_service import ReconciliationService

# Bucket A -- Critical Fix #7. All three routes below are gated by
# admin_or_bridge_required (routes/routes_app_version.py), which tries
# the Next.js Admin BFF's X-Admin-Bridge-Key first and falls back,
# completely unmodified, to the repository's existing admin_required
# JWT + ADMIN_USER_IDS allowlist check for any other caller -- no new
# auth mechanism, no RBAC, no change to the admin login flow.
#
# Admin Orders BFF Auth Fix / Admin Orders BFF Completion: GET
# /admin/api/orders, PUT /admin/api/order/<id>, and POST
# /admin/api/resend/<id> were all previously @admin_required only --
# OrderList.tsx called each of them directly from the browser with no
# Authorization header at all, so every real GET request was silently
# rejected (401 {"msg": "Missing Authorization Header"}), which
# OrderList.tsx then handed to orders.map() unchecked, crashing the
# Admin Dashboard. All three now accept the same bridge credential the
# Next.js server-only BFF routes send (app/api/admin/orders/route.ts,
# app/api/admin/orders/[id]/route.ts, app/api/admin/orders/[id]/resend/
# route.ts) -- no business-logic change.
from routes.routes_app_version import admin_or_bridge_required
from modules.consultation.booking import booking_summary


admin_orders_bp = Blueprint('admin_orders', __name__)

@admin_orders_bp.route('/admin/api/orders', methods=['GET'])
@admin_or_bridge_required
def get_all_orders():
    orders = Order.query.filter(customer_order_filter()).order_by(Order.created_at.desc()).all()

    data = []
    for o in orders:
        data.append({
            "id": o.id,
            "name": o.name,
            "email": o.email,
            "phone": o.phone,                 # ✅ NEW: phone pass to frontend
            "report_name": o.product,         # ✅ map: product → report_name
            "payment_status": o.status,       # ✅ map: status → payment_status
            "order_time": o.created_at.isoformat() if o.created_at else None,
            "report_stage": o.report_stage or "Pending",        # ✅ placeholder (abhi column nahi)
            "pdf_url": f"/admin/download/{o.id}" if o.pdf_url else None,
            "language": o.language or "en",
            # Admin Orders P0 fixes: the Edit modal needs the order's
            # EXISTING place/birth data to know what "unchanged" means
            # (previously these were never returned at all, so the modal
            # always opened blank and every save silently overwrote real
            # data with empty strings). email_status is needed to tell
            # "still generating" apart from "emailed and cleaned up" apart
            # from "delivery failed" -- report_stage alone can't.
            "dob": o.dob,
            "tob": o.tob,
            "pob": o.pob,
            "latitude": o.latitude,
            "longitude": o.longitude,
            "email_status": o.email_status,
            # Astrologer consultation: astrologer, preferred date/slot, question (None otherwise).
            "consultation": booking_summary(o),
        })

    return jsonify(data), 200

# ------------------- RESEND ORDER ------------------- #
@admin_orders_bp.route('/admin/api/resend/<int:order_id>', methods=['POST'])
@admin_or_bridge_required
def resend_order(order_id):
    service = ReconciliationService()
    order = Order.query.get(order_id)
    if order is not None and order.report_stage == "Failed":
        # Paid order whose report generation failed: the same Resend button
        # re-runs generation through the existing resume path (PAID-only,
        # atomic claim, Failed -> Processing), which then emails the PDF.
        result = service.resume(order_id)
        if not result.resumed:
            return jsonify({
                "error": "Report regeneration is not currently eligible.",
                "reason": result.decision.reason,
                "report_stage": result.decision.report_stage,
            }), 409
        return jsonify({
            "message": f"Report regeneration started for order {order_id}",
            "task_id": result.task_id,
        }), 200
    result = service.retry_delivery(order_id)
    if result.decision.report_stage is None:
        return jsonify({"error": "Order not found"}), 404
    if not result.resumed:
        return jsonify({
            "error": "Report delivery retry is not currently eligible.",
            "reason": result.decision.reason,
            "report_stage": result.decision.report_stage,
        }), 409
    return jsonify({
        "message": f"Report delivery retry accepted for order {order_id}",
        "task_id": result.task_id,
    }), 200

# ------------------- UPDATE ORDER ------------------- #
@admin_orders_bp.route('/admin/api/order/<int:order_id>', methods=['PUT'])
@admin_or_bridge_required
def update_order(order_id):
    from flask import request

    order = Order.query.get(order_id)
    if not order:
        return jsonify({"error": "Order not found"}), 404

    data = request.get_json()
    print("[DEBUG] Incoming Data:", data)   # ✅ Add this line to check payload

    # Admin Orders P0 fix: minimum contract-level guard against a stale-
    # coordinate mismatch -- a request that CHANGES pob must bring a
    # genuinely valid, non-sentinel latitude/longitude pair with it. An
    # unchanged pob (or a request that omits pob entirely) is untouched,
    # exactly as before; this does not redesign the endpoint or its
    # allowed-field contract.
    new_pob = data.get("pob")
    if new_pob is not None and new_pob != order.pob:
        try:
            lat_val = float(data.get("latitude"))
            lng_val = float(data.get("longitude"))
        except (TypeError, ValueError):
            return jsonify({
                "error": "invalid_place",
                "message": "Changing the place of birth requires a valid latitude/longitude from a genuine place selection.",
            }), 400
        if not (-90 <= lat_val <= 90 and -180 <= lng_val <= 180) or (lat_val == 0 and lng_val == 0):
            return jsonify({
                "error": "invalid_place",
                "message": "latitude/longitude are missing or outside valid geographic ranges for the new place.",
            }), 400

    # ✅ update only allowed fields
    order.dob = data.get("dob", order.dob)
    order.tob = data.get("tob", order.tob)
    order.pob = data.get("pob", order.pob)
    order.latitude = data.get("latitude", order.latitude)
    order.longitude = data.get("longitude", order.longitude)

    # save changes
    db.session.commit()

    return jsonify({"message": f"Order {order_id} updated successfully"}), 200


# ------------------- ADMIN FREE TEST REPORT ------------------- #
# Lets the owner check a paid report end to end (generation -> PDF -> email)
# without paying for it. Admin-gated exactly like the routes above. It
# goes through the same validation and the same create-and-dispatch path a
# verified payment uses, but records the Order at amount_paise=0, so it never
# counts as revenue. No payment, no purchase-measurement event.
@admin_orders_bp.route('/admin/api/test-report', methods=['POST'])
@admin_or_bridge_required
def create_admin_test_report():
    from flask import request
    from modules.payments.report_product_registry import ReportProduct
    from modules.payments.order_service import (
        OrderService, OrderValidationError, ReportDispatchError, validate_report_order_fields,
    )

    data = request.get_json(silent=True) or {}
    slug = str(data.get("report_slug") or data.get("product") or "").strip().lower()
    payload = {
        "name": data.get("name"),
        "email": data.get("email"),
        "phone": data.get("phone"),
        "product": slug,
        "report_slug": slug,
        "dob": data.get("dob"),
        "tob": data.get("tob"),
        "pob": data.get("pob"),
        "latitude": data.get("latitude"),
        "longitude": data.get("longitude"),
        "language": data.get("language") or "en",
    }
    if data.get("partner") is not None:
        payload["partner"] = data.get("partner")

    product = ReportProduct.query.get(slug) if slug else None
    if product is None or not product.active:
        return jsonify({"error": "unknown_product", "message": f"No active report product {slug!r}."}), 400
    try:
        validate_report_order_fields(product, payload)
        created = OrderService().create_paid_report_order(payload, amount_paise=0)
    except OrderValidationError as exc:
        return jsonify({"error": "invalid_order", "message": str(exc)}), 400
    except ReportDispatchError as exc:
        return jsonify({"error": "dispatch_failed", "order_id": exc.order_id}), 500
    except ValueError as exc:
        return jsonify({"error": "invalid_order", "message": str(exc)}), 400

    print(f"[ADMIN TEST REPORT] order {created.order_id} product={slug} amount_paise=0")
    body = {
        "message": f"Test report started for order {created.order_id}. PDF will be emailed to {payload['email']}.",
        "order_id": created.order_id,
        "task_id": created.task_id,
    }
    claim = _admin_tracker_claim_code(created.order_id)
    if claim:
        body["tracker_claim_code"] = claim
    return jsonify(body), 200


def _admin_tracker_claim_code(order_id):
    """Lal Kitab app tracker claim code for an admin test order (owner/reviewer testing).

    Shown only to the admin, so test codes don't depend on the PDF claim page switch.
    Never fails the request; None when tokens aren't configured or the order doesn't qualify.
    """
    try:
        from modules.lal_kitab import tracker_service, tracker_tokens
        if not tracker_tokens.configured():
            return None
        order = db.session.get(Order, order_id)
        if not tracker_service.is_report_order(order):
            return None
        _, code = tracker_service.ensure_order_entitlement(order)
        return tracker_tokens.display_code(code)
    except Exception as exc:  # the report still goes out
        try:
            db.session.rollback()
        except Exception:
            pass
        print(f"[ADMIN TEST REPORT] tracker claim code skipped: {type(exc).__name__}")
        return None
