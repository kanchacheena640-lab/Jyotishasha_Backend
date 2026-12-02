# modules/models_asknow_request.py

"""
One row per Ask Now question the app sent with a `request_id`.

Lets a retry of the same question (after the phone's request timed out on
a slow network) get the already-generated answer back instead of being
charged a second time. `status` is "pending" while the answer is being
generated and "done" once `response_json` holds the 200 response body.
"""

from datetime import datetime

from extensions import db


class AskNowRequest(db.Model):
    __tablename__ = "asknow_requests"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "request_id", name="uq_asknow_requests_user_request"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    # app_users.id by convention, same as FreeDailyQuestion/ChatPack.
    user_id = db.Column(db.Integer, nullable=False, index=True)
    request_id = db.Column(db.String(64), nullable=False)
    source = db.Column(db.String(8), nullable=False)  # "free" | "pack"
    status = db.Column(db.String(12), nullable=False, default="pending")
    response_json = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
