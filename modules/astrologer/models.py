"""The Jyotishasha Astrologer app has no login: the Google Play subscription is the account.

Nothing here tells who the astrologer or a client is. Tokens are kept as hashes, the question never."""
from datetime import datetime

from extensions import db


class AstrologerSubscription(db.Model):
    __tablename__ = "astrologer_subscriptions"

    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)  # of the Play purchase token
    app_token_hash = db.Column(db.String(64), nullable=False, index=True)
    product = db.Column(db.String(40), nullable=False)
    order_id = db.Column(db.String(64), nullable=True)
    balance_order_id = db.Column(db.String(64), nullable=True)  # the paid month the AI balance belongs to
    used_units = db.Column(db.BigInteger, nullable=False, default=0)
    auto_renew = db.Column(db.Boolean, nullable=False, default=False)
    expires_at = db.Column(db.DateTime, nullable=False)  # UTC
    checked_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)  # when Google was last asked
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class AstrologerAsk(db.Model):
    """The answer waits here for the phone, for a day at most."""
    __tablename__ = "astrologer_asks"

    id = db.Column(db.Integer, primary_key=True)
    subscription_id = db.Column(db.Integer, nullable=False)
    request_id = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(8), nullable=False, default="running")  # "running" | "done" | "failed"
    answer = db.Column(db.JSON(none_as_null=True), nullable=True)
    units = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    __table_args__ = (db.UniqueConstraint("subscription_id", "request_id", name="uq_astrologer_ask"),)
