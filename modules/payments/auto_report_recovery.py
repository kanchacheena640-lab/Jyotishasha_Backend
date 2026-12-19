"""Bounded paid-report recovery. Run via an isolated scheduler, never in a web request.

The durable operator flags are also emitted as JSON to the scheduler's logs.
No alert is sent externally by this module. Route its alerts in the approved
monitor after staging validation. Default CLI is read-only.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json


MAX_ATTEMPTS = 2
RETRY_DELAY = timedelta(minutes=15)
OPERATOR_ACTIONS = {
    "PAYMENT_STATE_MISMATCH": "Compare the captured payment with the order before any retry.",
    "GENERATION_STALLED": "Check worker and queue state, then resume the existing order.",
    "SMTP_ACCEPTANCE_UNKNOWN": "Check relay acceptance/bounces before resending; never retry blindly.",
    "DELIVERY_PERMANENT_FAILURE": "Check recipient or SMTP configuration; then retry delivery.",
    "UNKNOWN_STATE": "Inspect this order's state before any retry.",
    "RECOVERY_EXHAUSTED": "Inspect the order and retry manually after correcting the cause.",
}


def decide(order, now: datetime):
    """Return (phase, action). A live/stale worker is never assumed dead."""
    if order.status != "PAID" or order.payment_status != "PAID":
        return "payment", "PAYMENT_STATE_MISMATCH"
    if order.email_status == "SENT":
        return None
    if order.email_status == "SENDING":
        at = order.email_last_attempt_at or order.paid_at
        if now - at >= timedelta(minutes=20):
            return "delivery", "SMTP_ACCEPTANCE_UNKNOWN"
        return None
    if order.report_stage in ("Queued", "Processing"):
        at = order.processing_started_at or order.paid_at
        threshold = timedelta(minutes=15 if order.report_stage == "Queued" else 90)
        if now - at >= threshold:
            return "generation", "GENERATION_STALLED"
        return None
    if order.report_stage in ("Pending", "Failed"):
        return "generation", "DISPATCH" if order.report_stage == "Pending" else "RESUME"
    if order.report_stage != "Ready":
        return "generation", "UNKNOWN_STATE"
    if order.email_status == "NOT_ATTEMPTED":
        if now - (order.processing_started_at or order.paid_at) >= RETRY_DELAY:
            return "delivery", "RETRY_DELIVERY"
        return None
    if order.email_status == "FAILED":
        if order.email_error in ("SMTP_TEMPORARY_REJECTION", "ARTIFACT_UNAVAILABLE"):
            if now - (order.email_last_attempt_at or order.paid_at) >= RETRY_DELAY:
                return "delivery", "RETRY_DELIVERY"
            return None
        return "delivery", "DELIVERY_PERMANENT_FAILURE"
    return "delivery", "UNKNOWN_STATE"


def _claim(db, sql, order_id, phase, now):
    row = db.session.execute(sql("""
        INSERT INTO report_recovery_state (order_id, phase, attempts, last_attempt_at)
        VALUES (:id, :phase, 1, :now)
        ON CONFLICT (order_id, phase) DO UPDATE
            SET attempts = report_recovery_state.attempts + 1,
                last_attempt_at = EXCLUDED.last_attempt_at
        WHERE report_recovery_state.attempts < :max_attempts
          AND (report_recovery_state.last_attempt_at IS NULL
               OR report_recovery_state.last_attempt_at <= :cutoff)
        RETURNING attempts
    """), dict(id=order_id, phase=phase, now=now, max_attempts=MAX_ATTEMPTS,
                cutoff=now - RETRY_DELAY)).scalar_one_or_none()
    db.session.commit()
    return row


def _alert(db, sql, order, phase, reason, now, emit):
    result = db.session.execute(sql("""
        INSERT INTO report_recovery_state (order_id, phase, attempts, last_reason, alerted_at)
        VALUES (:id, :phase, 0, :reason, :now)
        ON CONFLICT (order_id, phase) DO UPDATE
            SET last_reason = EXCLUDED.last_reason, alerted_at = EXCLUDED.alerted_at
        WHERE report_recovery_state.last_reason IS DISTINCT FROM EXCLUDED.last_reason
        RETURNING attempts
    """), dict(id=order.id, phase=phase, reason=reason, now=now)).scalar_one_or_none()
    db.session.commit()
    if result is not None:
        emit({"event": "paid_report_operator_required", "order_id": order.id,
              "stage": phase, "reason": reason, "attempts": result,
              "minutes_since_payment": max(0, int((now - order.paid_at).total_seconds() // 60)),
              "next_action": OPERATOR_ACTIONS[reason]})


def recover_paid_reports(since, *, apply=False, limit=50, emit=None):
    from sqlalchemy import text
    from extensions import db
    from modules.payments.reconciliation_service import ReconciliationService
    from modules.payments.report_generation_dispatcher import (
        ReportGenerationDispatcher, ReportGenerationDispatchStatus,
    )

    emit = emit or (lambda data: print(json.dumps(data), flush=True))
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    rows = db.session.execute(text("""
        WITH latest_payment AS (
            SELECT order_id, MAX(created_at) AS paid_at
            FROM processed_payments
            WHERE provider = 'RAZORPAY' AND created_at >= :since AND created_at <= :ready_before
              AND order_id IS NOT NULL
            GROUP BY order_id
        )
        SELECT o.id, o.status, o.payment_status, o.report_stage, o.processing_started_at,
               o.email_status, o.email_last_attempt_at, o.email_error, p.paid_at
        FROM latest_payment p
        JOIN orders o ON o.id = p.order_id
        WHERE o.product NOT LIKE 'consultation_%'
          AND (o.email_status <> 'SENT' OR o.status <> 'PAID' OR o.payment_status <> 'PAID')
        ORDER BY p.paid_at DESC
    """), {"since": since, "ready_before": now - RETRY_DELAY}).all()

    dispatcher = ReportGenerationDispatcher()
    service = ReconciliationService(dispatcher)
    selected = 0
    for order in rows:
        decision = decide(order, now)
        if decision is None:
            continue
        phase, action = decision
        if not apply:
            emit({"event": "paid_report_recovery_preview", "order_id": order.id,
                  "stage": phase, "action": action})
            continue
        if action in OPERATOR_ACTIONS:
            _alert(db, text, order, phase, action, now, emit)
            continue
        if selected >= limit:
            continue
        existing = db.session.execute(text("""
            SELECT attempts, last_attempt_at FROM report_recovery_state
            WHERE order_id = :id AND phase = :phase
        """), {"id": order.id, "phase": phase}).first()
        if existing and existing.last_attempt_at and now - existing.last_attempt_at < RETRY_DELAY:
            continue
        if existing and existing.attempts >= MAX_ATTEMPTS:
            _alert(db, text, order, phase, "RECOVERY_EXHAUSTED", now, emit)
            continue
        attempt = _claim(db, text, order.id, phase, now)
        if attempt is None:
            continue
        selected += 1
        try:
            if action == "DISPATCH":
                outcome = dispatcher.dispatch_if_pending(order.id)
                success = outcome.status == ReportGenerationDispatchStatus.DISPATCHED
            elif action == "RESUME":
                success = service.resume(order.id).resumed
            else:
                success = service.retry_delivery(order.id, allow_not_attempted=True).resumed
        except Exception:
            db.session.rollback()
            success = False
        emit({"event": "paid_report_recovery_attempt", "order_id": order.id,
              "stage": phase, "action": action, "attempt": attempt, "accepted": success})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since-utc", required=True, help="First eligible payment timestamp, including timezone.")
    parser.add_argument("--apply", action="store_true", help="Enable real recovery. Omit for read-only preview.")
    args = parser.parse_args()
    since = datetime.fromisoformat(args.since_utc.replace("Z", "+00:00"))
    if since.tzinfo is None:
        parser.error("--since-utc must have an explicit timezone")
    from app import app
    with app.app_context():
        recover_paid_reports(since.astimezone(timezone.utc).replace(tzinfo=None), apply=args.apply)


if __name__ == "__main__":
    main()
