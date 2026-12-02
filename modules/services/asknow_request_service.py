# modules/services/asknow_request_service.py

"""
Idempotent Ask Now questions.

The app sends a `request_id` with each question and reuses it when it
retries after a timeout. The first request claims the id ("pending"),
generates and charges as usual, then stores its 200 response ("done").
A retry with the same id gets that stored response back without touching
quota, or 409 "in_progress" while the first request is still generating.

A request that fails (no quota, generation error) releases its claim so
the same id can be tried again. A claim left "pending" longer than
STALE_PENDING (the worker died mid-generation) is treated as released.

Every helper is failure-isolated where noted: bookkeeping must never turn
an answer the user already paid for into an error.
"""

import json
import logging
import re
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.models_asknow_request import AskNowRequest

logger = logging.getLogger("asknow_request")

STALE_PENDING = timedelta(minutes=3)
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def normalize_request_id(raw):
    """The request id if it is a plain 8-64 char token, else None
    (older app builds send none and keep today's behavior)."""
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    return value if _REQUEST_ID_RE.match(value) else None


def claim_request(user_id: int, request_id: str, source: str):
    """
    Returns one of:
      ("new", None)      -- this call owns the id; generate and charge.
      ("done", payload)  -- already answered; return payload, charge nothing.
      ("pending", None)  -- another call is still generating this id.
    """
    for _ in range(2):
        db.session.add(
            AskNowRequest(
                user_id=user_id, request_id=request_id, source=source, status="pending"
            )
        )
        try:
            db.session.commit()
            return "new", None
        except IntegrityError:
            db.session.rollback()

        row = AskNowRequest.query.filter_by(
            user_id=user_id, request_id=request_id
        ).first()
        if row is None:
            continue  # released between our insert and this read; retry once
        if row.status == "done" and row.response_json:
            try:
                return "done", json.loads(row.response_json)
            except ValueError:
                logger.warning("asknow_request: unreadable stored response id=%s", row.id)
                return "pending", None
        if datetime.utcnow() - (row.updated_at or row.created_at) > STALE_PENDING:
            db.session.delete(row)
            db.session.commit()
            continue
        return "pending", None
    return "pending", None


def complete_request(user_id: int, request_id: str, payload: dict) -> None:
    """Stores the 200 response for replay. Failure-isolated."""
    try:
        row = AskNowRequest.query.filter_by(
            user_id=user_id, request_id=request_id
        ).first()
        if row is None:
            return
        row.status = "done"
        row.response_json = json.dumps(payload, ensure_ascii=False, default=str)
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("asknow_request: failed to store response")


def release_request(user_id: int, request_id: str) -> None:
    """Drops a pending claim after a failed attempt. Failure-isolated."""
    try:
        AskNowRequest.query.filter_by(
            user_id=user_id, request_id=request_id, status="pending"
        ).delete(synchronize_session=False)
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("asknow_request: failed to release claim")
