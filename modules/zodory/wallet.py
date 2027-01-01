"""What a phone owns: questions left and reports bought. Every purchase is checked with Google and counted once."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.zodory.models import ZodoryPurchase, ZodoryQuestion, ZodoryWallet

logger = logging.getLogger("zodory")

PACKAGE = "com.zodory.app"
PACK, PACK_QUESTIONS = "prashna_10", 10
# product: how many different birth dates one purchase may be used for (a typing mistake can be corrected)
REPORTS = {"kama_report": 2, "samvatsara_2027": 2, "ardhanarishvara_report": 2}
CONSUMABLE = {PACK, "ardhanarishvara_report"}  # can be bought again; the others belong to the Google account
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # nothing that looks alike
CODE_LENGTH = 16
STREAK, FREEZE_EVERY = 7, 7
VOIDED_EVERY = 6 * 3600
_voided_checked = 0.0


class WalletError(Exception):
    def __init__(self, code: str, status: int):
        super().__init__(code)
        self.code, self.status = code, status


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _clean(code) -> str:
    return "".join(c for c in str(code or "").upper() if c in ALPHABET)


def create() -> tuple[ZodoryWallet, str]:
    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    row = ZodoryWallet(code_hash=_hash(code), credits=0)
    db.session.add(row)
    db.session.commit()
    return row, "-".join(code[i:i + 4] for i in range(0, CODE_LENGTH, 4))


def find(code, lock: bool = False) -> ZodoryWallet:
    code = _clean(code)
    query = ZodoryWallet.query.filter_by(code_hash=_hash(code))
    row = (query.populate_existing().with_for_update() if lock else query).first() if len(code) == CODE_LENGTH else None
    if row is None:
        raise WalletError("unknown_code", 401)
    return row


def _owned(wallet_id: int, product: str | None = None):
    query = ZodoryPurchase.query.filter_by(wallet_id=wallet_id, refunded_at=None)
    return query.filter_by(product=product) if product else query


def _iso(day) -> str | None:
    return day.isoformat() if day else None


def view(wallet: ZodoryWallet) -> dict:
    return {
        "credits": wallet.credits,
        "free_day": _iso(wallet.free_day),
        "gift": wallet.gift or 0,
        "streak": {"days": wallet.streak_days or 0, "last": _iso(wallet.streak_last), "freeze": _iso(wallet.freeze_day)},
        "reports": [{"id": p.id, "product": p.product, "used": bool(p.people)}
                    for p in _owned(wallet.id).order_by(ZodoryPurchase.id) if p.product in REPORTS],
    }


def restore(code, own_code=None) -> ZodoryWallet:
    """The wallet of a recovery code. What this phone already had moves into it, so nothing is lost."""
    wallet = find(code, lock=True)
    if own_code and _clean(own_code) != _clean(code):
        try:
            old = find(own_code, lock=True)
        except WalletError:
            old = None
        if old is not None:
            wallet.credits += old.credits
            wallet.free_day = max((d for d in (wallet.free_day, old.free_day) if d), default=None)
            wallet.gift = max(wallet.gift or 0, old.gift or 0)  # never more than one waits
            if old.streak_last and (wallet.streak_last is None or (old.streak_last, old.streak_days)
                                    > (wallet.streak_last, wallet.streak_days)):
                wallet.streak_days, wallet.streak_last, wallet.freeze_day = old.streak_days, old.streak_last, old.freeze_day
            ZodoryPurchase.query.filter_by(wallet_id=old.id).update({"wallet_id": wallet.id})
            ZodoryQuestion.query.filter_by(wallet_id=old.id).update({"wallet_id": wallet.id})
            db.session.delete(old)
    db.session.commit()
    return wallet


def delete(wallet: ZodoryWallet) -> None:
    ZodoryQuestion.query.filter_by(wallet_id=wallet.id).delete()
    ZodoryPurchase.query.filter_by(wallet_id=wallet.id).update({"wallet_id": None, "people": []})
    db.session.delete(wallet)
    db.session.commit()


def mark_day(code, on) -> dict:
    """The small thing of the day is done. Seven of them earn a question; one missed day a week is forgiven."""
    wallet = find(code, lock=True)
    last, earned = wallet.streak_last, False
    if last is None or on > last:
        missed = (on - last).days - 1 if last else None
        if missed == 0:
            wallet.streak_days += 1
        elif missed == 1 and wallet.streak_days and (wallet.freeze_day is None or (on - wallet.freeze_day).days > FREEZE_EVERY):
            wallet.streak_days += 1
            wallet.freeze_day = on - timedelta(days=1)
        else:
            wallet.streak_days = 1
        wallet.streak_last = on
        if wallet.streak_days >= STREAK:
            wallet.streak_days = 0
            earned = not wallet.gift
            wallet.gift = 1  # never more than one waits
    db.session.commit()
    return {"earned": earned, "wallet": view(wallet)}


def _give(wallet: ZodoryWallet, token_hash: str, product: str, order_id=None) -> None:
    db.session.add(ZodoryPurchase(token_hash=token_hash, wallet_id=wallet.id, product=product,
                                  order_id=order_id, people=[]))
    if product == PACK:
        wallet.credits += PACK_QUESTIONS


def redeem(code, product: str, token: str, provider=None) -> ZodoryWallet:
    """A purchase of the app. Asking again with the same token changes nothing."""
    from modules.payments.google_play_models import GooglePlayVerificationStatus as S
    if product != PACK and product not in REPORTS:
        raise WalletError("unknown_product", 400)
    find(code)
    db.session.rollback()  # no database connection is held while Google answers
    if provider is None:
        from modules.payments.google_play_provider import GooglePlayProvider
        provider = GooglePlayProvider()
    play = provider.verify_product_purchase(purchase_token=token, product_id=product, package_name=PACKAGE)
    if play.verification_status in (S.AUTH_ERROR, S.NETWORK_ERROR, S.UNKNOWN_ERROR):
        logger.error("zodory purchase check failed: %s", play.verification_status)
        raise WalletError("play_unavailable", 503)
    if play.verification_status != S.VERIFIED:
        raise WalletError("purchase_invalid", 400)
    if play.purchase_state == 2:
        raise WalletError("purchase_pending", 409)
    if play.purchase_state != 0:
        raise WalletError("purchase_canceled", 400)
    for _ in range(2):
        wallet = find(code, lock=True)
        known = ZodoryPurchase.query.filter_by(token_hash=_hash(token)).populate_existing().with_for_update().first()
        if known is None:
            _give(wallet, _hash(token), product, play.order_id)
        elif known.refunded_at is not None:
            db.session.rollback()
            raise WalletError("purchase_canceled", 400)
        elif known.wallet_id != wallet.id:
            if product in CONSUMABLE:
                db.session.rollback()
                raise WalletError("used_elsewhere", 409)  # the recovery code brings it back
            known.wallet_id = wallet.id  # bought by this Google account: it follows to the new phone
        try:
            db.session.commit()
            return wallet
        except IntegrityError:  # the same token at the same moment: it is known now
            db.session.rollback()
    raise WalletError("busy", 503)


def gift(code, product: str) -> ZodoryWallet:
    """The owner gives a pack or a report, to test the app or to make good for a problem."""
    if product != PACK and product not in REPORTS:
        raise WalletError("unknown_product", 400)
    wallet = find(code, lock=True)
    _give(wallet, _hash("gift:" + secrets.token_hex(16)), product, "gift")
    db.session.commit()
    return wallet


def _person_key(*dates: str) -> str:
    secret = os.getenv("SECRET_KEY") or current_app.config.get("SECRET_KEY") or ""
    if not secret:
        raise WalletError("play_unavailable", 503)
    return hmac.new(str(secret).encode(), ("zodory:" + ":".join(dates)).encode(), hashlib.sha256).hexdigest()[:32]


def use_report(wallet: ZodoryWallet, product: str, purchase_id, dates: list) -> int:
    """The purchase this report is read with. Raises if there is none left for these birth dates."""
    key = _person_key(*dates)
    query = _owned(wallet.id, product).order_by(ZodoryPurchase.id).populate_existing().with_for_update()
    rows = [p for p in query if purchase_id is None or p.id == purchase_id]
    row = (next((p for p in rows if key in p.people), None) or next((p for p in rows if not p.people), None)
           or (next((p for p in rows if len(p.people) < REPORTS[product]), None) if purchase_id is not None
               or product not in CONSUMABLE else None))
    if row is None:
        db.session.rollback()
        raise WalletError("report_used" if rows else "payment_required", 402)
    if key not in row.people:
        row.people = [*row.people, key]
    db.session.commit()
    return row.id


# ---- refunds ----

def take_back(tokens) -> int:
    """Refunded purchases: the report goes, and so do the questions of the pack that are still there."""
    hashes = [_hash(t) for t in tokens if t]
    done = 0
    for token_hash in hashes:
        row = ZodoryPurchase.query.filter_by(token_hash=token_hash, refunded_at=None).with_for_update().first()
        if row is None:
            continue
        row.refunded_at = datetime.utcnow()
        if row.product == PACK and row.wallet_id:
            wallet = db.session.get(ZodoryWallet, row.wallet_id, with_for_update=True, populate_existing=True)
            if wallet is not None:
                wallet.credits = max(0, wallet.credits - PACK_QUESTIONS)
        db.session.commit()
        done += 1
    db.session.rollback()
    return done


def _voided_tokens() -> list:
    from config.google_play_config import get_android_publisher_session
    session = get_android_publisher_session()
    if session is None:
        return []
    url = f"https://androidpublisher.googleapis.com/androidpublisher/v3/applications/{PACKAGE}/purchases/voidedpurchases"
    tokens, page = [], None
    for _ in range(10):
        answer = session.get(url, params={"token": page} if page else None, timeout=15)
        answer.raise_for_status()
        body = answer.json()
        tokens += [v.get("purchaseToken") for v in body.get("voidedPurchases") or []]
        page = (body.get("tokenPagination") or {}).get("nextPageToken")
        if not page:
            break
    return tokens


def check_refunds_sometimes() -> None:
    """Every few hours, when somebody opens the app, ask Google which purchases were refunded."""
    global _voided_checked
    if time.monotonic() - _voided_checked < VOIDED_EVERY and _voided_checked:
        return
    _voided_checked = time.monotonic()
    if ZodoryPurchase.query.filter(ZodoryPurchase.order_id != "gift").first() is None:
        return

    def work(app):
        with app.app_context():
            try:
                take_back(_voided_tokens())
            except Exception as exc:
                db.session.rollback()
                logger.error("zodory refund check failed: %s", type(exc).__name__)
    threading.Thread(target=work, args=(current_app._get_current_object(),), daemon=True).start()
