"""Webhook payload -> saved events -> private replies."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy import and_, or_
from sqlalchemy.dialects.postgresql import insert

from extensions import db
from modules.comment_dm import meta_client
from modules.comment_dm.matching import build_message, find_rule
from modules.comment_dm.models import FAILED, PENDING, SENDING, SENT, CommentDmEvent, CommentDmRule

_logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
STUCK_AFTER = timedelta(minutes=10)
RETRY_SECONDS = 70
REPLY_WINDOW = timedelta(days=7)  # Meta's limit for a private reply


def comments_in(payload: dict) -> list[dict]:
    """New comments by other people in a Meta webhook body, in one shape for both platforms."""
    platform = {"instagram": "instagram", "page": "facebook"}.get(payload.get("object"))
    found = []
    if not platform or not meta_client.configured(platform):
        return found
    own_id = meta_client.account_id(platform)
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if platform == "instagram":
                if change.get("field") != "comments":
                    continue
                comment_id, text = value.get("id"), value.get("text")
                media_id = (value.get("media") or {}).get("id")
            else:
                if (change.get("field"), value.get("item"), value.get("verb")) != ("feed", "comment", "add"):
                    continue
                comment_id, text, media_id = value.get("comment_id"), value.get("message"), value.get("post_id")
            author = str((value.get("from") or {}).get("id") or "")
            # Our own replies on the post must never trigger a message.
            if author in (own_id, str(entry.get("id"))) or not comment_id or not text:
                continue
            found.append({"platform": platform, "comment_id": str(comment_id)[:100], "text": str(text),
                          "media_id": str(media_id)[:100] if media_id else None})
    return found


def save_matches(payload: dict) -> int:
    """Store each comment that has a keyword. Repeated deliveries of a comment are ignored."""
    comments = comments_in(payload)
    if not comments:
        return 0
    rules = CommentDmRule.query.filter_by(active=True).order_by(CommentDmRule.id).all()
    saved = 0
    for c in comments:
        match = find_rule(c["text"], rules)
        if match:
            now = datetime.utcnow()
            saved += db.session.execute(insert(CommentDmEvent).values(
                platform=c["platform"], comment_id=c["comment_id"], media_id=c["media_id"], rule_id=match[0].id,
                keyword=match[1][:100], status=PENDING, attempts=0, created_at=now, updated_at=now,
            ).on_conflict_do_nothing(index_elements=["comment_id"])).rowcount
    db.session.commit()
    return saved


def _claim() -> CommentDmEvent | None:
    """Take one waiting event, so that two web workers never send the same one."""
    now = datetime.utcnow()
    event = CommentDmEvent.query.filter(
        CommentDmEvent.created_at > now - REPLY_WINDOW,
        CommentDmEvent.attempts < MAX_ATTEMPTS,
        or_(and_(CommentDmEvent.status == PENDING,
                 or_(CommentDmEvent.attempts == 0, CommentDmEvent.updated_at < now - timedelta(minutes=1))),
            and_(CommentDmEvent.status == SENDING, CommentDmEvent.updated_at < now - STUCK_AFTER)),
    ).order_by(CommentDmEvent.id).with_for_update(skip_locked=True).first()
    if event:
        event.status, event.updated_at = SENDING, now
        event.attempts += 1
    db.session.commit()
    return event


def send_waiting() -> int:
    """Send every waiting reply. Also picks up ones left behind by a restart or a Meta outage."""
    sent = 0
    while event := _claim():
        rule = db.session.get(CommentDmRule, event.rule_id) if event.rule_id else None
        try:
            if rule is None:
                raise meta_client.MetaError("rule was deleted", retry=False)
            meta_client.send_private_reply(event.platform, event.comment_id, build_message(rule, event.platform))
            event.status, event.error = SENT, None
            sent += 1
        except meta_client.MetaError as exc:
            event.status = PENDING if exc.retry and event.attempts < MAX_ATTEMPTS else FAILED
            event.error = str(exc)[:300]
            _logger.warning("[comment-dm] event %s not sent: %s", event.id, event.error)
        event.updated_at = datetime.utcnow()
        db.session.commit()
    return sent


def _retries_left() -> bool:
    return db.session.query(CommentDmEvent.id).filter(
        CommentDmEvent.status == PENDING, CommentDmEvent.attempts < MAX_ATTEMPTS,
        CommentDmEvent.created_at > datetime.utcnow() - REPLY_WINDOW).first() is not None


def process_in_background(app, delay: float = 0) -> None:
    """Meta wants a quick 200, so sending happens after the answer. Failed sends get another try after a minute."""
    def run():
        again = False
        with app.app_context():
            try:
                send_waiting()
                again = _retries_left()
                meta_client.refresh_instagram_token()
            except Exception:
                db.session.rollback()
                _logger.exception("[comment-dm] background send failed")
            finally:
                db.session.remove()
        if again:
            process_in_background(app, RETRY_SECONDS)
    timer = threading.Timer(delay, run)
    timer.daemon = True
    timer.start()
