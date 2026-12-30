"""One row per person who has used their one free question. Only a hash of the email is kept."""
from datetime import datetime

from extensions import db


class AskFreeUse(db.Model):
    __tablename__ = "ask_free_uses"

    id = db.Column(db.Integer, primary_key=True)
    person_key = db.Column(db.String(64), nullable=False, unique=True)
    channel = db.Column(db.String(8), nullable=False)  # "web" | "app"
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
