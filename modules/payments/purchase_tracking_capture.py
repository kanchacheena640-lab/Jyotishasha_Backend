"""Stage verified report purchases from the committed payment ledger.

This is a capture-only reconciliation command. It never dispatches an
external analytics event or changes checkout/fulfillment. The immutable
migration watermark prohibits picking up historical incidents.
"""

import argparse
import os
from datetime import datetime, timezone


# Join to the exact paid order claim, not "any paid-looking row".  Dates in
# processed_payments are naive UTC, matching the existing revenue service.
# Store consent decisions for future gating, not buyer/browser identifiers.
_CANDIDATES = """
SELECT o.id,
       'ord_' || CAST(o.id AS VARCHAR),
       p.created_at, o.amount_paise, o.currency, o.product,
       a.consent_analytics, a.consent_advertising
FROM processed_payments AS p
JOIN orders AS o ON o.id = p.order_id
JOIN report_products AS rp ON rp.report_slug = o.product
LEFT JOIN order_attributions AS a ON a.order_id = o.id
WHERE p.provider = 'RAZORPAY'
  AND o.payment_status = 'PAID' AND o.status = 'PAID'
  AND p.payment_id = o.razorpay_payment_id
  AND p.reference = o.razorpay_order_id
  AND p.created_at >= (SELECT starts_at_utc FROM purchase_capture_watermark WHERE id = 1)
  AND p.created_at >= :go_live_utc AND p.created_at <= :now_utc
  AND o.amount_paise > 0 AND o.currency IN ('INR', 'USD')
  AND rp.generator IN ('focused_v1', 'focused_dual_v1', 'standard_v1', 'love_premium_v1')
  AND NOT EXISTS (SELECT 1 FROM purchase_tracking_outbox AS q WHERE q.order_id = o.id)
ORDER BY p.created_at, o.id
LIMIT :batch
"""

CAPTURE_SQL = """
INSERT INTO purchase_tracking_outbox
    (order_id, transaction_id, paid_at_utc, amount_paise, currency,
     report_slug, analytics_consent, advertising_consent)
""" + _CANDIDATES + """
ON CONFLICT (order_id) DO NOTHING
"""

PREVIEW_SQL = "SELECT COUNT(*) FROM (" + _CANDIDATES + ") AS eligible"


def parse_cutover(value):
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if t.tzinfo is None:
            raise ValueError
        return t.astimezone(timezone.utc).replace(tzinfo=None)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use explicit RFC3339 date/time with UTC offset") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go-live", type=parse_cutover, required=True)
    parser.add_argument("--batch", type=int, default=100)
    parser.add_argument("--apply", action="store_true", help="persist rows locally (no external sends)")
    args = parser.parse_args(argv)
    if not 1 <= args.batch <= 1000:
        parser.error("--batch must be between 1 and 1000")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if args.go_live >= now:
        parser.error("--go-live must already have started")

    from sqlalchemy import create_engine, text

    uri = os.environ.get("PURCHASE_CAPTURE_DATABASE_URL")
    if not uri:
        parser.error("PURCHASE_CAPTURE_DATABASE_URL is required")
    params = {"go_live_utc": args.go_live, "now_utc": now, "batch": args.batch}
    try:
        engine = create_engine(uri, hide_parameters=True)
        try:
            with engine.begin() as conn:
                watermark = conn.execute(text("SELECT id FROM purchase_capture_watermark WHERE id = 1")).scalar()
                if watermark != 1:
                    raise RuntimeError("watermark unavailable")
                if args.apply:
                    count = conn.execute(text(CAPTURE_SQL), params).rowcount
                    print(f"captured={count}; outbound_delivery=disabled")
                else:
                    count = conn.execute(text(PREVIEW_SQL), params).scalar()
                    print(f"eligible_in_batch={count}; dry_run=true; outbound_delivery=disabled")
        finally:
            engine.dispose()
    except Exception:
        # Keep DB URLs, exception SQL text, bind values and tracebacks out of job logs.
        parser.exit(1, "purchase capture failed; check database access and migration status\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
