"""What an astrologer has paid for. Google Play is asked every time; the app's word is never enough."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.astrologer.models import AstrologerSubscription

logger = logging.getLogger("astrologer")

PACKAGE = "com.jyotishasha.astrologer"
# One unit is what one input token of the bigger model costs (USD 2 per million on 02-01-2027), so a month of
# 1,000,000 units costs about Rs 180. The app shows only a balance in percent.
MONTHLY_UNITS = {"own_name_monthly": 0, "ai_help_monthly": 1_000_000, "pro_monthly": 2_500_000}
# A cancelled plan was paid until its last day. Google keeps the plan on for a while when a payment fails.
WITH_ACCESS = {"SUBSCRIPTION_STATE_ACTIVE", "SUBSCRIPTION_STATE_IN_GRACE_PERIOD", "SUBSCRIPTION_STATE_CANCELED"}
CHECK_EVERY = timedelta(hours=48)  # the app asks once a day; this is how long a refunded plan can still ask the AI
TEST_TOKEN = "test:"
TEST_DAYS = 30


class PlanError(Exception):
    def __init__(self, code: str, status: int):
        super().__init__(code)
        self.code, self.status = code, status


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _app_token(token_hash: str) -> str:
    """The same purchase gives the same app token, so an astrologer's two phones do not log each other out."""
    secret = os.getenv("SECRET_KEY") or current_app.config.get("SECRET_KEY") or ""
    if not secret:
        raise PlanError("play_unavailable", 503)
    return hmac.new(str(secret).encode(), ("astrologer:" + token_hash).encode(), hashlib.sha256).hexdigest()


def monthly_units(product: str) -> int:
    """ASTROLOGER_UNITS_AI_HELP_MONTHLY / ASTROLOGER_UNITS_PRO_MONTHLY change a month's balance without a deploy."""
    value = os.getenv(f"ASTROLOGER_UNITS_{product.upper()}", "")
    return int(value) if value.isdigit() else MONTHLY_UNITS.get(product, 0)


def balance_percent(row: AstrologerSubscription) -> int:
    total = monthly_units(row.product)
    if total <= 0 or row.used_units >= total:
        return 0
    return max(1, round(100 * (total - row.used_units) / total))  # 0 only when nothing can be asked


def _view(row: AstrologerSubscription, app_token: str) -> dict:
    return {"plan": row.product, "app_token": app_token, "auto_renew": row.auto_renew,
            "expires_at": row.expires_at.replace(microsecond=0).isoformat() + "Z", "balance_percent": balance_percent(row)}


NO_PLAN = {"plan": "free", "app_token": None, "auto_renew": False, "expires_at": None, "balance_percent": 0}


def _locked(token_hash: str):
    return (AstrologerSubscription.query.filter_by(token_hash=token_hash).populate_existing().with_for_update().first())


def _store(token: str, product: str, expires_at: datetime, auto_renew: bool, order_id, paid: bool, linked=None) -> dict:
    """`paid`: this order is a paid month. A failed renewal has an order of its own, but no new balance."""
    token_hash = _hash(token)
    app_token = _app_token(token_hash)
    for _ in range(2):
        row = _locked(token_hash)
        if row is None:
            row = AstrologerSubscription(token_hash=token_hash, balance_order_id=order_id, used_units=0)
            old = _locked(_hash(linked)) if linked else None
            if old is not None and old.expires_at > datetime.utcnow():
                before, after = monthly_units(old.product), monthly_units(product)
                if before and after <= before:  # a bigger plan is paid in full at once (the app asks Play for that)
                    row.used_units = min(after, old.used_units * after // before)  # a smaller one is not
                old.expires_at = datetime.utcnow()
            db.session.add(row)
        elif paid and order_id and order_id != row.balance_order_id:
            row.balance_order_id, row.used_units = order_id, 0
        row.app_token_hash, row.product, row.order_id = _hash(app_token), product, order_id
        row.expires_at, row.auto_renew, row.checked_at = expires_at, auto_renew, datetime.utcnow()
        try:
            db.session.commit()
            return _view(row, app_token)
        except IntegrityError:  # the same purchase at the same moment from another phone
            db.session.rollback()
    raise PlanError("busy", 503)


def _close(token: str) -> dict:
    row = _locked(_hash(token))
    if row is not None:
        row.expires_at = min(row.expires_at, datetime.utcnow())
        row.auto_renew, row.checked_at = False, datetime.utcnow()
    db.session.commit()
    return dict(NO_PLAN)


def _test_session(token: str) -> dict:
    """Trying the AI before the plans are on Google Play. Off unless ASTROLOGER_TEST_CODE is set in Render."""
    code = (os.getenv("ASTROLOGER_TEST_CODE") or "").strip()
    if len(code) < 12 or not hmac.compare_digest(token[len(TEST_TOKEN):].encode(), code.encode()):
        raise PlanError("purchase_invalid", 400)
    row = AstrologerSubscription.query.filter_by(token_hash=_hash(token)).first()
    now = datetime.utcnow()
    fresh = row is None or row.expires_at <= now
    order_id = f"test-{now:%Y%m%d%H%M}" if fresh else row.order_id
    until = now + timedelta(days=TEST_DAYS) if fresh else row.expires_at
    db.session.rollback()
    return _store(token, "pro_monthly", until, False, order_id, paid=True)


def session(token: str, provider=None) -> dict:
    """Play purchase token in; the plan, its last day, the AI balance and the app's own token out."""
    from modules.payments.google_play_models import GooglePlayVerificationStatus as S
    if token.startswith(TEST_TOKEN):
        return _test_session(token)
    if provider is None:
        from modules.payments.google_play_provider import GooglePlayProvider
        provider = GooglePlayProvider()
    play = provider.verify_subscription_purchase(purchase_token=token, package_name=PACKAGE)
    if play.verification_status in (S.AUTH_ERROR, S.NETWORK_ERROR, S.UNKNOWN_ERROR):
        logger.error("astrologer purchase check failed: %s", play.verification_status)
        raise PlanError("play_unavailable", 503)
    if play.verification_status != S.VERIFIED:
        raise PlanError("purchase_invalid", 400)
    if play.purchase_state == "SUBSCRIPTION_STATE_PENDING":
        raise PlanError("purchase_pending", 409)
    if play.product_id not in MONTHLY_UNITS:
        raise PlanError("unknown_product", 400)
    expires = play.expiry_time
    if expires is not None and expires.tzinfo is not None:
        expires = expires.astimezone(timezone.utc).replace(tzinfo=None)
    if play.purchase_state not in WITH_ACCESS or expires is None or expires <= datetime.utcnow():
        return _close(token)
    return _store(token, play.product_id, expires, bool(play.auto_renewing), play.order_id,
                  paid=play.purchase_state != "SUBSCRIPTION_STATE_IN_GRACE_PERIOD", linked=play.linked_purchase_token)


def find(app_token: str, lock: bool = False) -> AstrologerSubscription:
    """The plan behind the app's token. 401 tells the app to call /session again."""
    query = AstrologerSubscription.query.filter_by(app_token_hash=_hash(app_token or ""))
    row = (query.populate_existing().with_for_update() if lock else query).first() if app_token else None
    if row is None or row.expires_at <= datetime.utcnow() or datetime.utcnow() - row.checked_at > CHECK_EVERY:
        raise PlanError("session", 401)
    return row
