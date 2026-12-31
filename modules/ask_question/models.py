"""Who has used the one free question (only a hash of the email is kept), and the app's streaks."""
from datetime import datetime

from extensions import db


class AskFreeUse(db.Model):
    __tablename__ = "ask_free_uses"

    id = db.Column(db.Integer, primary_key=True)
    person_key = db.Column(db.String(64), nullable=False, unique=True)
    channel = db.Column(db.String(8), nullable=False)  # "web" | "app" | "app-own"
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    # App only: did the answer match, and the one more try after the birth details were corrected.
    birth_key = db.Column(db.String(64), nullable=True)  # hash of the details the answer was made from
    verdict = db.Column(db.String(3), nullable=True)  # "yes" | "no"
    retried_at = db.Column(db.DateTime, nullable=True)
    retry_verdict = db.Column(db.String(3), nullable=True)


class AskStreak(db.Model):
    """The app's 7-day streak. No foreign key, so it never blocks an account deletion (which removes the row)."""
    __tablename__ = "ask_streaks"

    user_id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    days = db.Column(db.Integer, nullable=False, default=0)  # 1 to 7
    last_day = db.Column(db.Date, nullable=False)  # the user's own calendar day
    reward_until = db.Column(db.DateTime, nullable=True)  # UTC; an unused earned question, never more than one
    shares = db.Column(db.Integer, nullable=False, default=0, server_default="0")  # days of this streak with a share, 0 to 2
    last_share = db.Column(db.Date, nullable=True)


class AskVisitStep(db.Model):
    """What one visit to the website's challenge page did (funnel.py). No name, email, account or birth detail."""
    __tablename__ = "ask_visit_steps"

    id = db.Column(db.Integer, primary_key=True)
    visit_id = db.Column(db.String(64), nullable=False)  # random, made by the browser, ends with the tab
    step = db.Column(db.String(16), nullable=False)
    detail = db.Column(db.String(40), nullable=True)  # which question ("q1" to "q4"), or an error code
    source = db.Column(db.String(40), nullable=False, default="direct")
    language = db.Column(db.String(2), nullable=False, default="hi")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    __table_args__ = (db.UniqueConstraint("visit_id", "step", name="uq_ask_visit_step"),)
