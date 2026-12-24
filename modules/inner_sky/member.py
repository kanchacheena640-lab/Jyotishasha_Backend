"""The five Ask Now questions a member gets every 30 days."""
from datetime import datetime, timedelta

from extensions import db
from modules.models_chat_pack import ChatPack
from modules.models_premium_subscription import CurrentEntitlement

QUESTIONS = 5
EVERY = timedelta(days=30)
PLANS = {"INNER_SKY_MONTHLY", "INNER_SKY_YEARLY"}


def member_profiles() -> list:
    """Profile ids with a running paid plan."""
    rows = CurrentEntitlement.query.filter(CurrentEntitlement.plan.in_(PLANS),
                                           CurrentEntitlement.status.in_(("ACTIVE", "GRACE"))).all()
    return [r.profile_id for r in rows]


def grant_questions(user_id: int, profile_id: int) -> bool:
    """Adds a pack of five when a paying member's last one is 30 days old or more. True if added."""
    # The row lock makes two calls at the same moment wait for each other.
    row = CurrentEntitlement.query.filter_by(profile_id=profile_id).with_for_update().first()
    if row is None or row.plan not in PLANS or row.status not in ("ACTIVE", "GRACE"):
        db.session.rollback()
        return False
    reference = f"INNER_SKY:{profile_id}"
    now = datetime.utcnow()
    if ChatPack.query.filter(ChatPack.razorpay_order_id == reference, ChatPack.created_at > now - EVERY).first():
        db.session.rollback()
        return False
    db.session.add(ChatPack(user_id=user_id, amount=0, questions_total=QUESTIONS, questions_used=0, status="success",
                            razorpay_order_id=reference, razorpay_payment_id=reference, created_at=now, verified_at=now))
    db.session.commit()
    return True
