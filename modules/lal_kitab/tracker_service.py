"""Lal Kitab Upay tracker entitlements.

Rules (14-12-2026): every paid report order (any report, website or app) gives one
tracker; every lk_tracker_50d Play purchase gives one tracker. A tracker is
unused -> active (activated in the app; runs 50 days from activation) -> expired.
Tracker progress itself lives only on the phone.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.lal_kitab import tracker_tokens as tokens
from modules.lal_kitab.entitlement_models import AppEntitlement

TRACKER_DAYS = 50
MAX_REDEEMS = 10                   # same code on reinstall / new phone, but not endlessly shared
KIND_REPORT = "report"
KIND_TRACKER = "tracker_50"
CONSULTATION_GENERATOR = "consultation_v1"


class TrackerError(Exception):
    def __init__(self, err: str, status: int):
        super().__init__(err)
        self.err, self.status = err, status


def tracker_product_id() -> str:
    return os.getenv("LK_TRACKER_PRODUCT_ID", "").strip() or "lk_tracker_50d"


def _now() -> datetime:
    return datetime.utcnow()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def order_source(order_id: int) -> str:
    return _sha(f"order:{int(order_id)}")


def play_source(product_id: str, purchase_token: str) -> str:
    return _sha(f"play:{product_id}:{purchase_token}")


def is_report_order(order) -> bool:
    """Any PAID report order. Consultations (no report) never qualify."""
    if order is None or getattr(order, "status", None) != "PAID" or not getattr(order, "product", None):
        return False
    from modules.payments.report_product_registry import ReportProduct
    product = db.session.get(ReportProduct, order.product)
    return product is None or product.generator != CONSULTATION_GENERATOR


def _get_or_create(source_hash: str, **fields) -> AppEntitlement:
    row = AppEntitlement.query.filter_by(source_hash=source_hash).first()
    if row is not None:
        return row
    row = AppEntitlement(id=secrets.token_urlsafe(16), source_hash=source_hash, redeem_count=0,
                        created_at=_now(), **fields)
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError:                      # concurrent first call for the same purchase
        db.session.rollback()
        row = AppEntitlement.query.filter_by(source_hash=source_hash).first()
        if row is None:
            raise
    return row


def ensure_order_entitlement(order) -> tuple[AppEntitlement, str]:
    """Idempotent per order. Returns (entitlement, claim code). Needs LK_TOKEN_SECRET."""
    code = tokens.claim_code_for_order(order.id)
    hashed = tokens.code_hash(code)
    row = _get_or_create(order_source(order.id), kind=KIND_REPORT, product=(order.product or "")[:100] or None,
                         code_hash=hashed, purchased_at=getattr(order, "created_at", None))
    if row.code_hash != hashed:                 # only after a secret rotation: keep the printed code valid
        row.code_hash = hashed
        db.session.commit()
    return row, code


def state(row: AppEntitlement, now: datetime | None = None) -> str:
    now = now or _now()
    if row.revoked_at is not None:
        return "revoked"
    if row.activated_at is None:
        return "unused"
    return "expired" if row.expires_at is not None and now >= row.expires_at else "active"


def _iso(dt):
    return dt.replace(microsecond=0).isoformat() + "Z" if dt else None


def view(row: AppEntitlement) -> dict:
    """Response body for the app (signed token + plain fields)."""
    now = _now()
    st = state(row, now)
    exp = int((row.expires_at - datetime(1970, 1, 1)).total_seconds()) if row.expires_at else None
    token = tokens.sign({"ref": row.id, "k": row.kind, "st": st, "exp": exp,
                         "iat": int((now - datetime(1970, 1, 1)).total_seconds())})
    days_left = None
    if st == "active":
        days_left = max(0, (row.expires_at - now).days + (1 if (row.expires_at - now).seconds else 0))
    return {"ok": True, "token": token, "kind": row.kind, "state": st, "days": TRACKER_DAYS,
            "activated_at": _iso(row.activated_at), "expires_at": _iso(row.expires_at),
            "days_left": days_left, "server_time": _iso(now)}


def _touch(row: AppEntitlement) -> None:
    row.last_seen_at = _now()
    db.session.commit()


def redeem(code: str) -> AppEntitlement:
    """code is already normalized. Unknown -> invalid_code (generic)."""
    row = AppEntitlement.query.filter_by(code_hash=tokens.code_hash(code)).first()
    if row is None or row.kind != KIND_REPORT:
        raise TrackerError("invalid_code", 404)
    if row.revoked_at is not None:
        raise TrackerError("revoked", 403)
    if (row.redeem_count or 0) >= MAX_REDEEMS:
        raise TrackerError("code_limit", 409)
    row.redeem_count = (row.redeem_count or 0) + 1
    _touch(row)
    return row


def from_token(token) -> AppEntitlement:
    payload = tokens.verify(token)
    if payload is None:
        raise TrackerError("token_invalid", 401)
    row = db.session.get(AppEntitlement, payload["ref"])
    if row is None:
        raise TrackerError("token_invalid", 401)
    return row


def activate(row: AppEntitlement) -> AppEntitlement:
    """Sets activated_at once, server-side. Idempotent; expired/revoked cannot restart."""
    if row.revoked_at is not None:
        raise TrackerError("revoked", 403)
    if row.activated_at is None:
        now = _now()
        AppEntitlement.query.filter_by(id=row.id, activated_at=None).update(
            {"activated_at": now, "expires_at": now + timedelta(days=TRACKER_DAYS), "last_seen_at": now},
            synchronize_session=False)
        db.session.commit()
        db.session.refresh(row)
    if state(row) == "expired":
        raise TrackerError("expired", 410)
    return row


def unlock_play_report(purchase_token: str) -> AppEntitlement:
    """App report purchase: the report confirm flow already verified the token with Google and
    recorded it in processed_payments -> order. Same entitlement as that order's PDF claim code."""
    from models import Order
    from modules.models_processed_payments import ProcessedPayment
    paid = ProcessedPayment.query.filter_by(provider="GOOGLE_PLAY", payment_id=purchase_token).first()
    if paid is None or not paid.order_id:
        raise TrackerError("not_ready", 409)
    order = db.session.get(Order, paid.order_id)
    if not is_report_order(order):
        raise TrackerError("purchase_invalid", 400)
    row, _ = ensure_order_entitlement(order)
    if row.revoked_at is not None:
        raise TrackerError("revoked", 403)
    _touch(row)
    return row


def _naive_utc(dt):
    if dt is None or dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def unlock_play_tracker(purchase_token: str, product_id: str, provider=None) -> AppEntitlement:
    """Paid lk_tracker_50d: verify with Google (no order, no report), then one entitlement per token."""
    from modules.payments.google_play_models import GooglePlayVerificationStatus as S
    if provider is None:
        from modules.payments.google_play_provider import GooglePlayProvider
        provider = GooglePlayProvider()
    result = provider.verify_product_purchase(purchase_token=purchase_token, product_id=product_id,
                                              package_name=tokens.play_package())
    source = play_source(product_id, purchase_token)
    if result.verification_status in (S.AUTH_ERROR, S.NETWORK_ERROR, S.UNKNOWN_ERROR):
        raise TrackerError("play_unavailable", 503)
    if result.verification_status != S.VERIFIED:
        raise TrackerError("purchase_invalid", 400)
    if result.purchase_state == 2:
        raise TrackerError("purchase_pending", 409)
    if result.purchase_state != 0:
        existing = AppEntitlement.query.filter_by(source_hash=source).first()
        if existing is not None and existing.revoked_at is None:   # refunded / canceled later
            existing.revoked_at = _now()
            db.session.commit()
        raise TrackerError("purchase_canceled", 400)
    row = _get_or_create(source, kind=KIND_TRACKER, product=product_id,
                         purchased_at=_naive_utc(result.purchase_time))
    if row.revoked_at is not None:
        raise TrackerError("revoked", 403)
    _touch(row)
    return row
