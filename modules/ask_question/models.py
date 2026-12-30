"""Who has used the one free question (only a hash is kept), and the contact a website buyer left."""
from datetime import datetime

from extensions import db


class AskFreeUse(db.Model):
    __tablename__ = "ask_free_uses"

    id = db.Column(db.Integer, primary_key=True)
    person_key = db.Column(db.String(64), nullable=False, unique=True)
    channel = db.Column(db.String(8), nullable=False)  # "web" | "app" | "birth"
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class AskBuyer(db.Model):
    __tablename__ = "ask_buyers"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    contact = db.Column(db.String(120), nullable=False)  # phone or email, as typed before paying
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
