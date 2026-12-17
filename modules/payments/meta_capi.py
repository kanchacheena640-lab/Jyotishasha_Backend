# modules/payments/meta_capi.py

"""
Meta Conversions API (CAPI) -- server-side `Purchase` for every paid
website report Order, so Meta still learns about a sale when the browser
pixel is blocked or the buyer closes the tab before the thank-you step.

DEDUP (one sale is never counted twice)
    event_name "Purchase" + event_id "ord_<Order.id>" -- exactly the
    transaction_id the browser already pushes to the dataLayer
    (modules/payments/purchase_measurement.py). The GTM Meta Purchase tag
    must send the same value as its Event ID; Meta then keeps one of the
    two events. Our own retries reuse the same event_id too.

WHEN
    * Right after the one transaction that finalizes an Order PAID
      (PaymentFinalizationService -> FINALIZED), in a background thread,
      so the payment response is never delayed.
    * `python -m modules.payments.meta_capi --retry` re-sends failed ones
      (safe to run on a schedule; Meta accepts events up to 7 days old).

GATES (all must hold, else nothing is sent)
    * META_CAPI_ENABLED=true, META_PIXEL_ID and META_CAPI_ACCESS_TOKEN set.
    * The Order is PAID via Razorpay, amount > 0, not the internal QA phone.
    * Paid at/after META_CAPI_GO_LIVE_UTC (no history replay) and within
      7 days.
    * The order's attribution row exists and advertising identifiers are
      allowed for that buyer (same rule as the browser). Otherwise the
      delivery is recorded as `skipped` and never sent.

DATA SENT
    Hashed (SHA-256) email, phone and country; fbc/fbp cookies, client IP
    and user agent only as captured with consent at checkout; value,
    currency, product slug. Nothing else -- no name, birth details or
    payment ids. Tokens, payloads and identifiers are never logged.

Never raises into the payment path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

_logger = logging.getLogger(__name__)

DEFAULT_GRAPH_VERSION = "v25.0"
SITE_ORIGIN = "https://www.jyotishasha.com"
MAX_ATTEMPTS = 5
MAX_EVENT_AGE = timedelta(days=7)
HTTP_TIMEOUT_SECONDS = 10
QA_PHONES = {"9999999999", "919999999999", "09999999999"}


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def event_id_for_order(order_id: int) -> str:
    return f"ord_{int(order_id)}"


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_email(email: Any) -> Optional[str]:
    if not isinstance(email, str):
        return None
    e = email.strip().lower()
    return e if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", e) else None


def normalize_phone(phone: Any, default_country_code: str = "91") -> Optional[str]:
    """Digits only, with country code (Meta's rule). A 10-digit Indian
    mobile gets 91; a leading 0 trunk prefix is dropped."""
    if not isinstance(phone, str):
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = default_country_code + digits
    return digits if 11 <= len(digits) <= 15 else None


def is_qa_phone(phone: Any) -> bool:
    return isinstance(phone, str) and re.sub(r"\D", "", phone) in QA_PHONES


def major_units(amount_paise: int) -> float:
    return round(int(amount_paise) / 100.0, 2)


def build_purchase_event(*, order_id: int, product: str, amount_paise: int, currency: str,
                         email: Any, phone: Any, event_time: datetime,
                         landing_page: Optional[str] = None, fbc: Optional[str] = None,
                         fbp: Optional[str] = None, client_ip_address: Optional[str] = None,
                         client_user_agent: Optional[str] = None) -> Dict[str, Any]:
    user_data: Dict[str, Any] = {"country": [_sha256("in")]}
    em = normalize_email(email)
    if em:
        user_data["em"] = [_sha256(em)]
    ph = normalize_phone(phone)
    if ph:
        user_data["ph"] = [_sha256(ph)]
    if fbc:
        user_data["fbc"] = fbc
    if fbp:
        user_data["fbp"] = fbp
    if client_ip_address:
        user_data["client_ip_address"] = client_ip_address
    if client_user_agent:
        user_data["client_user_agent"] = client_user_agent

    if event_time.tzinfo is None:
        event_time = event_time.replace(tzinfo=timezone.utc)
    path = landing_page if isinstance(landing_page, str) and landing_page.startswith("/") else f"/reports/{product}"
    return {
        "event_name": "Purchase",
        "event_time": int(event_time.timestamp()),
        "event_id": event_id_for_order(order_id),
        "action_source": "website",
        "event_source_url": SITE_ORIGIN + path,
        "user_data": user_data,
        "custom_data": {
            "value": major_units(amount_paise),
            "currency": currency,
            "content_ids": [product],
            "content_type": "product",
            "order_id": event_id_for_order(order_id),
        },
    }


def config_from_env(env: Optional[Dict[str, str]] = None) -> Optional[Dict[str, Any]]:
    env = os.environ if env is None else env
    if (env.get("META_CAPI_ENABLED") or "").strip().lower() != "true":
        return None
    pixel_id = (env.get("META_PIXEL_ID") or "").strip()
    token = (env.get("META_CAPI_ACCESS_TOKEN") or "").strip()
    go_live_raw = (env.get("META_CAPI_GO_LIVE_UTC") or "").strip()
    if not pixel_id.isdigit() or not token or not go_live_raw:
        _logger.warning("meta_capi: enabled but META_PIXEL_ID / META_CAPI_ACCESS_TOKEN / META_CAPI_GO_LIVE_UTC missing -- nothing sent")
        return None
    try:
        go_live = datetime.fromisoformat(go_live_raw.replace("Z", "+00:00"))
        if go_live.tzinfo is None:
            raise ValueError
    except ValueError:
        _logger.warning("meta_capi: META_CAPI_GO_LIVE_UTC is not an ISO time with offset -- nothing sent")
        return None
    return {
        "pixel_id": pixel_id,
        "token": token,
        "graph_version": (env.get("META_GRAPH_API_VERSION") or DEFAULT_GRAPH_VERSION).strip(),
        "test_event_code": (env.get("META_CAPI_TEST_EVENT_CODE") or "").strip() or None,
        "go_live_utc": go_live.astimezone(timezone.utc).replace(tzinfo=None),
    }


def post_events(config: Dict[str, Any], events: list, http_post=None) -> Tuple[Optional[int], Optional[int], Optional[str]]:
    """POST to /{pixel}/events. Returns (http_status, events_received, short_error).
    The token travels in the form body, never in the URL, and is never logged."""
    if http_post is None:
        import requests
        http_post = requests.post
    url = f"https://graph.facebook.com/{config['graph_version']}/{config['pixel_id']}/events"
    body = {"data": json.dumps(events), "access_token": config["token"]}
    if config.get("test_event_code"):
        body["test_event_code"] = config["test_event_code"]
    try:
        resp = http_post(url, data=body, timeout=HTTP_TIMEOUT_SECONDS)
    except Exception as exc:  # network error
        return None, None, type(exc).__name__[:200]
    status = getattr(resp, "status_code", None)
    try:
        payload = resp.json()
    except Exception:
        payload = {}
    if status == 200 and isinstance(payload, dict) and "events_received" in payload:
        return status, int(payload.get("events_received") or 0), None
    err = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(err, dict):
        short = f"{err.get('code')}/{err.get('error_subcode')}: {str(err.get('message') or '')[:120]}"
    else:
        short = "unexpected response"
    return status, None, short[:200]


# ---------------------------------------------------------------------------
# DB-backed sender
# ---------------------------------------------------------------------------

def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def send_purchase_for_order(order_id: int, *, config: Optional[Dict[str, Any]] = None, http_post=None) -> str:
    """Send (or record why not) the server Purchase for one Order.
    Returns a short status string. Never raises."""
    from extensions import db
    from models import MetaCapiDelivery, Order, OrderAttribution
    from modules.models_processed_payments import ProcessedPayment
    from modules.payments.order_attribution import advertising_identifiers_allowed
    from modules.payments.report_product_registry import ReportProduct

    try:
        config = config if config is not None else config_from_env()
        if config is None:
            return "disabled"

        order = db.session.get(Order, int(order_id))
        if order is None or order.payment_status != "PAID" or not order.razorpay_payment_id:
            return "not_paid"
        if order.amount_paise is None or int(order.amount_paise) <= 0:
            return "zero_amount"
        if is_qa_phone(order.phone):
            return "qa_order"

        delivery = db.session.get(MetaCapiDelivery, order.id)
        if delivery is not None and (delivery.status in ("sent", "skipped") or delivery.attempts >= MAX_ATTEMPTS):
            return delivery.status if delivery.status != "failed" else "attempts_exhausted"

        claim = (ProcessedPayment.query
                 .filter_by(order_id=order.id, provider="RAZORPAY", payment_id=order.razorpay_payment_id)
                 .order_by(ProcessedPayment.created_at.asc()).first())
        paid_at = claim.created_at if claim is not None else None
        if paid_at is None or paid_at < config["go_live_utc"]:
            return "before_go_live"
        now = _utcnow()
        if now - paid_at > MAX_EVENT_AGE:
            return "too_old"

        if delivery is None:
            delivery = MetaCapiDelivery(order_id=order.id, event_id=event_id_for_order(order.id),
                                        status="failed", attempts=0)
            db.session.add(delivery)

        attribution = OrderAttribution.query.filter_by(order_id=order.id).first()
        if attribution is None or not advertising_identifiers_allowed(
                attribution.consent_geo_policy, attribution.consent_advertising):
            delivery.status = "skipped"
            delivery.last_error = "no attribution" if attribution is None else "no advertising consent"
            db.session.commit()
            return "skipped"

        product = db.session.get(ReportProduct, order.product)
        currency = (getattr(order, "currency", None)
                    or (product.currency if product is not None and product.currency else "INR"))
        event = build_purchase_event(
            order_id=order.id, product=order.product, amount_paise=int(order.amount_paise), currency=currency,
            email=order.email, phone=order.phone, event_time=paid_at,
            landing_page=attribution.landing_page, fbc=attribution.fbc, fbp=attribution.fbp,
            client_ip_address=attribution.client_ip_address, client_user_agent=attribution.client_user_agent,
        )
        status, received, error = post_events(config, [event], http_post=http_post)

        delivery.attempts = (delivery.attempts or 0) + 1
        delivery.first_attempt_at = delivery.first_attempt_at or now
        delivery.last_attempt_at = now
        delivery.last_http_status = status
        delivery.events_received = received
        delivery.last_error = error
        if status == 200 and received:
            delivery.status = "sent"
            delivery.sent_at = now
        else:
            delivery.status = "failed"
        db.session.commit()
        if delivery.status != "sent":
            _logger.warning("meta_capi: Purchase for Order.id=%s not accepted (http=%s, attempt=%s): %s",
                            order.id, status, delivery.attempts, error)
        return delivery.status
    except Exception:
        try:
            db.session.rollback()
        except Exception:
            pass
        _logger.warning("meta_capi: send failed for Order.id=%r (swallowed)", order_id, exc_info=True)
        return "error"


def send_purchase_in_background(order_id: int) -> None:
    """Fire-and-forget from the payment path. Never raises."""
    try:
        if config_from_env() is None:
            return
        from flask import current_app
        app = current_app._get_current_object()

        def _run():
            with app.app_context():
                send_purchase_for_order(order_id)

        threading.Thread(target=_run, name=f"meta-capi-{order_id}", daemon=True).start()
    except Exception:
        _logger.warning("meta_capi: could not start background send for Order.id=%r", order_id, exc_info=True)


def retry_failed(limit: int = 50) -> Dict[str, int]:
    """Re-send failed deliveries and catch paid orders the inline send
    missed (e.g. a process restart). Safe to repeat."""
    from extensions import db
    from models import MetaCapiDelivery, Order
    from modules.models_processed_payments import ProcessedPayment

    config = config_from_env()
    if config is None:
        return {"disabled": 1}
    since = max(config["go_live_utc"], _utcnow() - MAX_EVENT_AGE)
    rows = (db.session.query(Order.id)
            .join(ProcessedPayment, ProcessedPayment.order_id == Order.id)
            .outerjoin(MetaCapiDelivery, MetaCapiDelivery.order_id == Order.id)
            .filter(ProcessedPayment.provider == "RAZORPAY", ProcessedPayment.created_at >= since,
                    Order.payment_status == "PAID", Order.amount_paise > 0)
            .filter((MetaCapiDelivery.order_id.is_(None))
                    | ((MetaCapiDelivery.status == "failed") & (MetaCapiDelivery.attempts < MAX_ATTEMPTS)))
            .distinct().limit(limit).all())
    counts: Dict[str, int] = {}
    for (oid,) in rows:
        result = send_purchase_for_order(oid, config=config)
        counts[result] = counts.get(result, 0) + 1
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description="Meta CAPI Purchase sender")
    parser.add_argument("--retry", action="store_true", help="send failed / missed purchases")
    parser.add_argument("--order", type=int, help="send one order id")
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args(argv)
    from factory import create_app
    app = create_app()
    with app.app_context():
        if args.order:
            print(f"order {args.order}: {send_purchase_for_order(args.order)}")
        elif args.retry:
            print(json.dumps(retry_failed(args.limit)))
        else:
            parser.error("use --retry or --order N")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
