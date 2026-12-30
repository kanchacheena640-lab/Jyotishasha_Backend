"""Comment-to-DM: Meta's webhook, and the owner's keyword -> link list.

Public (Meta only):
  GET  /api/meta/comment-webhook   one-time check when the webhook is added
  POST /api/meta/comment-webhook   comments, signed by Meta
Admin (admin_or_bridge_required):
  GET    /admin/api/comment-dm              rules with counts, last events, setup status
  POST   /admin/api/comment-dm              {keywords, link, message?, active?}
  POST   /admin/api/comment-dm/connect      ask Meta to send us comments; also tests the tokens
  PUT    /admin/api/comment-dm/<id>         same body
  DELETE /admin/api/comment-dm/<id>
"""
from datetime import datetime

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import func

from extensions import db
from modules.comment_dm import meta_client, service
from modules.comment_dm.matching import (
    DEFAULT_MESSAGE, MAX_MESSAGE_BYTES, build_message, is_allowed_link, split_keywords,
)
from modules.comment_dm.models import SENT, CommentDmEvent, CommentDmRule
from routes.routes_app_version import admin_or_bridge_required

routes_comment_dm = Blueprint("routes_comment_dm", __name__)

MAX_WEBHOOK_BYTES = 1024 * 1024


@routes_comment_dm.route("/api/meta/comment-webhook", methods=["GET"])
def comment_webhook_check():
    if request.args.get("hub.mode") == "subscribe" and meta_client.verify_token_ok(request.args.get("hub.verify_token")):
        return Response(request.args.get("hub.challenge", ""), mimetype="text/plain")
    return jsonify({"error": "forbidden"}), 403


@routes_comment_dm.route("/api/meta/comment-webhook", methods=["POST"])
def comment_webhook():
    if (request.content_length or 0) > MAX_WEBHOOK_BYTES:
        return jsonify({"error": "payload_too_large"}), 413
    if not meta_client.signature_ok(request.get_data(), request.headers.get("X-Hub-Signature-256")):
        return jsonify({"error": "bad_signature"}), 403
    payload = request.get_json(silent=True)
    if meta_client.enabled() and isinstance(payload, dict):
        service.save_matches(payload)
        service.process_in_background(current_app._get_current_object())
    return jsonify({"ok": True})


def _bad(message: str, code: int = 400):
    return jsonify({"error": "invalid_request", "message": message}), code


def _fill(rule: CommentDmRule) -> str | None:
    """Put the request body in the rule. Returns what is wrong, or None."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return "Request body missing."
    keywords = split_keywords(str(data.get("keywords") or ""))
    link = str(data.get("link") or "").strip()
    message = str(data.get("message") or "").strip() or None
    active = data.get("active", True) is True
    if not keywords or len(", ".join(keywords)) > 300 or any(len(k) > 100 for k in keywords):
        return "Keyword likho (kai spelling ho to comma se alag karo)."
    if not is_allowed_link(link) or len(link) > 500:
        return "Link https://www.jyotishasha.com/ se shuru hona chahiye."
    if message and "{link}" not in message:
        return "Message me {link} likhna zaroori hai, wahin link aayega."
    if active:
        with db.session.no_autoflush:
            for other in CommentDmRule.query.filter_by(active=True):
                same = set(keywords) & set(split_keywords(other.keywords))
                if other.id != rule.id and same:
                    return f"Keyword \"{sorted(same)[0]}\" pehle se ek doosre link par laga hai."
    rule.keywords, rule.link, rule.message, rule.active = ", ".join(keywords), link, message, active
    if len(build_message(rule, "instagram").encode()) > MAX_MESSAGE_BYTES:
        return "Message bahut lamba hai, chhota karo."
    return None


def _save(rule: CommentDmRule, code: int):
    problem = _fill(rule)
    if problem:
        db.session.rollback()
        return _bad(problem)
    db.session.add(rule)
    db.session.commit()
    return jsonify({"id": rule.id}), code


@routes_comment_dm.route("/admin/api/comment-dm", methods=["GET"])
@admin_or_bridge_required
def comment_dm_list():
    if meta_client.enabled():
        # Opening the list also sends anything left waiting.
        service.process_in_background(current_app._get_current_object())
    sent = dict(db.session.query(CommentDmEvent.rule_id, func.count()).filter(CommentDmEvent.status == SENT)
                .group_by(CommentDmEvent.rule_id).all())
    events = CommentDmEvent.query.order_by(CommentDmEvent.id.desc()).limit(30).all()
    return jsonify({
        "enabled": meta_client.enabled(),
        "instagram_ready": meta_client.configured("instagram"),
        "facebook_ready": meta_client.configured("facebook"),
        "default_message": DEFAULT_MESSAGE,
        "rules": [{"id": r.id, "keywords": r.keywords, "link": r.link, "message": r.message or "",
                   "active": r.active, "sent": sent.get(r.id, 0)}
                  for r in CommentDmRule.query.order_by(CommentDmRule.id.desc())],
        "events": [{"id": e.id, "platform": e.platform, "keyword": e.keyword, "status": e.status, "error": e.error,
                    "created_at": e.created_at.isoformat() + "Z"} for e in events],
    })


@routes_comment_dm.route("/admin/api/comment-dm", methods=["POST"])
@admin_or_bridge_required
def comment_dm_add():
    return _save(CommentDmRule(created_at=datetime.utcnow()), 201)


@routes_comment_dm.route("/admin/api/comment-dm/connect", methods=["POST"])
@admin_or_bridge_required
def comment_dm_connect():
    result = {}
    try:
        accounts = meta_client.instagram_accounts()
        if accounts:
            result["instagram_accounts"] = ", ".join(f"{a.get('username')} = {a.get('id')}" for a in accounts)
    except meta_client.MetaError as exc:
        result["instagram_accounts"] = str(exc)
    for platform in ("instagram", "facebook"):
        if meta_client.configured(platform):
            try:
                meta_client.subscribe(platform)
                result[platform] = "ok"
            except meta_client.MetaError as exc:
                result[platform] = str(exc)
    return jsonify(result)


@routes_comment_dm.route("/admin/api/comment-dm/<int:rule_id>", methods=["PUT", "DELETE"])
@admin_or_bridge_required
def comment_dm_change(rule_id):
    rule = db.session.get(CommentDmRule, rule_id)
    if rule is None:
        return _bad("Ye keyword ab list me nahi hai.", 404)
    if request.method == "PUT":
        return _save(rule, 200)
    db.session.delete(rule)
    db.session.commit()
    return jsonify({"deleted": rule_id})
