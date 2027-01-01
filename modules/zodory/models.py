"""Zodory has no login. A wallet is only a random code on the phone (its hash here) with the questions left."""
from datetime import datetime

from extensions import db


class ZodoryWallet(db.Model):
    __tablename__ = "zodory_wallets"

    id = db.Column(db.Integer, primary_key=True)
    code_hash = db.Column(db.String(64), nullable=False, unique=True)
    credits = db.Column(db.Integer, nullable=False, default=0)
    free_day = db.Column(db.Date, nullable=True)  # the reader's own date of the one free (challenge) question
    gift = db.Column(db.Integer, nullable=False, default=0, server_default="0")  # 1: a question earned by a full streak
    streak_days = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    streak_last = db.Column(db.Date, nullable=True)
    freeze_day = db.Column(db.Date, nullable=True)  # the last missed day that was forgiven
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ZodoryPurchase(db.Model):
    __tablename__ = "zodory_purchases"

    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)  # the Play token itself is not kept
    wallet_id = db.Column(db.Integer, nullable=True, index=True)  # empty after "Delete my data"
    product = db.Column(db.String(40), nullable=False)
    order_id = db.Column(db.String(64), nullable=True)
    # Keyed hashes of the birth dates a report was made for, so one purchase is not a report for everybody.
    people = db.Column(db.JSON, nullable=False, default=list)
    refunded_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ZodoryQuestion(db.Model):
    """The question is never kept. The answer waits here for the phone, for a day at most."""
    __tablename__ = "zodory_questions"

    id = db.Column(db.Integer, primary_key=True)
    wallet_id = db.Column(db.Integer, nullable=False)
    request_id = db.Column(db.String(64), nullable=False)
    source = db.Column(db.String(8), nullable=False)  # "free" | "pack"
    status = db.Column(db.String(8), nullable=False, default="running")  # "running" | "done" | "failed"
    answer = db.Column(db.JSON(none_as_null=True), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    __table_args__ = (db.UniqueConstraint("wallet_id", "request_id", name="uq_zodory_question"),)


class ZodoryCount(db.Model):
    """How often something was done on a day. No person, phone or id behind it."""
    __tablename__ = "zodory_counts"

    day = db.Column(db.Date, primary_key=True)
    name = db.Column(db.String(24), primary_key=True)
    detail = db.Column(db.String(24), primary_key=True, default="")
    total = db.Column(db.Integer, nullable=False, default=0)
