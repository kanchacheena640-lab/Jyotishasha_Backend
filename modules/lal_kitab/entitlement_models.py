"""app_entitlements: one Lal Kitab Upay tracker entitlement per paid report order or per
lk_tracker_50d Play purchase.

Holds NO personal data: no name, email, phone, birth details, raw purchase token or
claim code. source_hash / code_hash are one-way hashes (code_hash is keyed).
"""
from datetime import datetime

from extensions import db


class AppEntitlement(db.Model):
    __tablename__ = "app_entitlements"

    id = db.Column(db.String(32), primary_key=True)          # random; the token's "ref"
    kind = db.Column(db.String(20), nullable=False)           # report | tracker_50
    source_hash = db.Column(db.String(64), nullable=False)    # sha256("order:<id>") or sha256("play:<product>:<token>")
    code_hash = db.Column(db.String(64), nullable=True)       # keyed hash of the PDF claim code (report kind only)
    product = db.Column(db.String(100), nullable=True)        # report slug or Play product id
    redeem_count = db.Column(db.Integer, nullable=False, default=0)
    purchased_at = db.Column(db.DateTime, nullable=True)
    activated_at = db.Column(db.DateTime, nullable=True)
    expires_at = db.Column(db.DateTime, nullable=True)
    revoked_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    last_seen_at = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        db.UniqueConstraint("source_hash", name="uq_app_entitlements_source_hash"),
        db.UniqueConstraint("code_hash", name="uq_app_entitlements_code_hash"),
        db.CheckConstraint("kind IN ('report','tracker_50')", name="ck_app_entitlements_kind"),
    )
