"""Who has used the one free question (only a hash of the email is kept), and the app's streaks."""
from datetime import datetime

from extensions import db


class AskFreeUse(db.Model):
    __tablename__ = "ask_free_uses"

    id = db.Column(db.Integer, primary_key=True)
    person_key = db.Column(db.String(64), nullable=False, unique=True)
    channel = db.Column(db.String(8), nullable=False)  # "web" | "app"
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class AskStreak(db.Model):
    """The app's 7-day streak. No foreign key, so it never blocks an account deletion (which removes the row)."""
    __tablename__ = "ask_streaks"

    user_id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    days = db.Column(db.Integer, nullable=False, default=0)  # 1 to 7
    last_day = db.Column(db.Date, nullable=False)  # the user's own calendar day
    reward_until = db.Column(db.DateTime, nullable=True)  # UTC; an unused earned question, never more than one
