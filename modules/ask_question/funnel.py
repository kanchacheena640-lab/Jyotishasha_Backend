"""The challenge page's own numbers: what each visit did, step by step, and the money from the order tables.

A step counts once per visit, so every number means "visits that did this", and the steps can be divided by each other.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from extensions import db
from models import Order
from modules.ask_question.models import AskFreeUse, AskVisitStep
from modules.auth.models import User
from modules.consultation.booking import RECTIFICATION_SLUG
from modules.customer_emails.service import ignored_emails
from modules.models_chat_pack import ChatPack
from modules.services.chat_pack_service import CHALLENGE_PACK_AMOUNT

STEPS = ("view", "start", "submit", "signed_in", "answer", "yes", "partly", "no", "pack_click", "pack_paid", "time_click",
         "failed")
IST = timedelta(hours=5, minutes=30)
RECENT_VISITS = 40


def record(data: dict) -> bool:
    visit, step = data.get("visit"), data.get("step")
    if step not in STEPS or not isinstance(visit, str) or not re.fullmatch(r"[A-Za-z0-9-]{8,64}", visit):
        return False
    detail = data.get("detail")
    detail = detail if isinstance(detail, str) and re.fullmatch(r"[a-z0-9_]{1,40}", detail) else None
    source = re.sub(r"[^a-z0-9._-]", "", str(data.get("source") or "").lower())[:40] or "direct"
    db.session.execute(insert(AskVisitStep).values(
        visit_id=visit, step=step, detail=detail, source=source, language="en" if data.get("language") == "en" else "hi",
        created_at=datetime.utcnow()).on_conflict_do_nothing(constraint="uq_ask_visit_step"))
    db.session.commit()
    return True


def _table(rows) -> dict:
    out: dict = {}
    for key, step, count in rows:
        out.setdefault(str(key), dict.fromkeys(STEPS, 0))[step] = count
    return out


def stats(first: date, last: date) -> dict:
    """Both days included, as days in India."""
    start = datetime.combine(first, datetime.min.time()) - IST
    end = datetime.combine(last + timedelta(days=1), datetime.min.time()) - IST
    S = AskVisitStep
    inside = (S.created_at >= start, S.created_at < end)

    def by(column, *more):
        return _table(db.session.query(column, S.step, func.count()).filter(*inside, *more).group_by(column, S.step).all())

    total = dict.fromkeys(STEPS, 0)
    total.update(db.session.query(S.step, func.count()).filter(*inside).group_by(S.step).all())
    latest = [v for v, _ in db.session.query(S.visit_id, func.max(S.created_at)).filter(*inside).group_by(S.visit_id)
              .order_by(func.max(S.created_at).desc()).limit(RECENT_VISITS).all()]
    visits: dict = {v: None for v in latest}
    for row in S.query.filter(S.visit_id.in_(latest)).order_by(S.created_at, S.id).all():
        visit = visits[row.visit_id] = visits[row.visit_id] or {
            "at": row.created_at.isoformat() + "Z", "source": row.source, "language": row.language, "steps": []}
        visit["steps"].append({"step": row.step, "detail": row.detail,
                               "after": int((row.created_at - datetime.fromisoformat(visit["at"][:-1])).total_seconds())})
    return {
        "total": total,
        "by_question": by(S.detail, S.step.in_(("answer", "yes", "partly", "no")), S.detail.isnot(None)),
        "by_source": by(S.source),
        "by_language": by(S.language),
        "by_day": by(func.date(S.created_at + IST)),
        "failures": dict(db.session.query(func.coalesce(S.detail, "unknown"), func.count())
                         .filter(*inside, S.step == "failed").group_by(S.detail).all()),
        "visits": list(visits.values()),
        "money": _money(start, end),
        "app": _app(start, end),
    }


def _app(start: datetime, end: datetime) -> dict:
    """The app's free answers and what their readers said (yes / no only)."""
    F = AskFreeUse
    rows = (db.session.query(F.verdict, F.retry_verdict, F.retried_at)
            .filter(F.channel == "app", F.created_at >= start, F.created_at < end).all())
    return {"answers": len(rows), "yes": sum(v == "yes" for v, _, _ in rows), "no": sum(v == "no" for v, _, _ in rows),
            "retries": sum(t is not None for _, _, t in rows), "retry_yes": sum(r == "yes" for _, r, _ in rows),
            "retry_no": sum(r == "no" for _, r, _ in rows)}


def _money(start: datetime, end: datetime) -> dict:
    """Paid orders only, without the owner's own test accounts (INTERNAL_TEST_EMAILS)."""
    own = ignored_emails()
    packs = (db.session.query(User.email).select_from(ChatPack).outerjoin(User, User.id == ChatPack.user_id)
             .filter(ChatPack.status == "success", ChatPack.amount == CHALLENGE_PACK_AMOUNT,
                     ChatPack.razorpay_order_id.like("order_%"), ChatPack.created_at >= start, ChatPack.created_at < end).all())
    bookings = (db.session.query(Order.email, Order.payment_status)
                .filter(Order.product == RECTIFICATION_SLUG, Order.created_at >= start, Order.created_at < end).all())
    bookings = [(e, s) for e, s in bookings if (e or "").lower() not in own]
    return {
        "packs_paid": sum((e or "").lower() not in own for (e,) in packs),
        "bookings_started": len(bookings),
        "bookings_paid": sum((s or "").upper() == "PAID" for _, s in bookings),
    }
