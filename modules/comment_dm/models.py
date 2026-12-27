"""Tables for the comment-to-DM tool.

Privacy: no commenter name, user id or comment text is stored, only Meta's
comment id (needed to reply once and never twice) and what happened to it.
"""
from datetime import datetime

from extensions import db

PENDING, SENDING, SENT, FAILED = "pending", "sending", "sent", "failed"


class CommentDmRule(db.Model):
    __tablename__ = "comment_dm_rules"

    id = db.Column(db.Integer, primary_key=True)
    # Comma-separated spellings that all mean the same rule: "SHAADI, shadi, शादी".
    keywords = db.Column(db.String(300), nullable=False)
    link = db.Column(db.String(500), nullable=False)
    # Optional own text; must contain {link}. Empty = the standard message.
    message = db.Column(db.Text, nullable=True)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class CommentDmEvent(db.Model):
    """One matched comment. comment_id is UNIQUE, so Meta's repeated deliveries send one message."""
    __tablename__ = "comment_dm_events"

    id = db.Column(db.Integer, primary_key=True)
    platform = db.Column(db.String(10), nullable=False)  # instagram | facebook
    comment_id = db.Column(db.String(100), nullable=False, unique=True)
    media_id = db.Column(db.String(100), nullable=True)
    rule_id = db.Column(db.Integer, db.ForeignKey("comment_dm_rules.id", ondelete="SET NULL"), nullable=True)
    keyword = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(10), nullable=False, default=PENDING, index=True)
    attempts = db.Column(db.SmallInteger, nullable=False, default=0)
    error = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class CommentDmToken(db.Model):
    """The refreshed Instagram token, encrypted. Instagram tokens die after 60 days unless renewed."""
    __tablename__ = "comment_dm_tokens"

    id = db.Column(db.Integer, primary_key=True)
    platform = db.Column(db.String(10), nullable=False, unique=True)
    token_encrypted = db.Column(db.Text, nullable=False)
    # Hash of the env token this one came from: a new token pasted in Render takes over at once.
    source_hash = db.Column(db.String(64), nullable=False)
    refreshed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
