"""Ek Sawal Challenge: one free answer about life until today, then a pack of five questions about anything.

A deep answer takes up to a minute, so it is written on a thread and the page or app polls for it. The question is
counted in the same transaction that stores the answer: no answer, nothing used, also if the server restarts midway.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime

from flask import current_app

from extensions import db
from modules.ask_question import free_once, streak
from modules.ask_question.models import AskStreak
from modules.consult_desk import service as desk
from modules.models_asknow_request import AskNowRequest
from modules.models_chat_pack import ChatPack
from modules.models_free_daily import FreeDailyQuestion
from modules.services import asknow_desk
from modules.services.asknow_category_service import get_active_category_names
from modules.services.asknow_intent_service import record_intent_history
from modules.services.asknow_report_suggestion import suggested_report
from modules.services.asknow_request_service import STALE_PENDING, claim_request, release_request
from modules.services.chat_pack_service import get_pack_status

logger = logging.getLogger("ask_question")

FIRST_TRY_SECONDS = 100
TOTAL_SECONDS = 165  # below STALE_PENDING, so a slow answer is never started twice
MAX_RUNNING = 12
# The fixed free questions of the app and the website, word for word (AskNowFreeChallenge, lib/askChallenge.ts).
FIXED_QUESTIONS = frozenset((
    "मुझे अभी क्या परेशानी आ रही है?", "What's troubling me right now?",
    "मेरे पिछले 2 महीने कैसे गए?", "How have my last 2 months been?",
    "मेरी ज़िंदगी का सबसे मुश्किल समय कब था?", "When was the hardest time of my life?",
    "मेरे मन में अभी क्या चल रहा है?", "What's on my mind right now?",
))
FREE_SOURCES = ("free", "retry")  # both tell only about life until today
UNPAID_SOURCES = (*FREE_SOURCES, "open")


class AskError(Exception):
    def __init__(self, code: str, status: int):
        super().__init__(code)
        self.code, self.status = code, status


def free_daily_limit() -> int:
    try:
        return int(os.getenv("ASK_FREE_DAILY_LIMIT") or 100)
    except ValueError:
        return 100


def _never_asked(user_id: int) -> bool:
    """Nothing asked or bought so far, also not with an older app version."""
    return not (AskNowRequest.query.filter_by(user_id=user_id, status="done").first()
                or ChatPack.query.filter_by(user_id=user_id, status="success").first()
                or FreeDailyQuestion.query.filter(FreeDailyQuestion.user_id == user_id,
                                                  FreeDailyQuestion.last_used_date.isnot(None)).first())


def status(user_id: int) -> dict:
    """remaining = bought questions + the one earned by a streak ("reward").
    intro: a newcomer in the app, whose free answer is the challenge with its fixed questions. For everyone else in the
    app a free question is an own one about anything."""
    reward = 1 if streak.has_reward(db.session.get(AskStreak, user_id)) else 0
    free = not free_once.used(user_id)
    return {"free_available": free, "reward": reward, "intro": free and _never_asked(user_id),
            "free_retry": free_once.can_retry(user_id),
            "remaining": int(get_pack_status(user_id)["remaining"] or 0) + reward}


def _running(**filters) -> int:
    return AskNowRequest.query.filter_by(status="pending", **filters).filter(
        AskNowRequest.updated_at > datetime.utcnow() - STALE_PENDING).count()


def start(user_id: int, request_id: str, birth: dict, question: str, channel: str, retry: bool = False, history: list = ()) -> str:
    """"running", or "done" if this very question was already answered. The earned question goes first (it has a last date),
    then the pack, then the free one. In the app the free one goes before the pack: "free" is the challenge (fixed question,
    life until today), "open" an own question about anything. A fixed question never takes a paid one while the free one is there."""
    existing = AskNowRequest.query.filter_by(user_id=user_id, request_id=request_id).first()
    if existing is None:
        now = status(user_id)
        source = "reward" if now["reward"] else "pack" if now["remaining"] > 0 else "free"
        if now["free_available"] and question in FIXED_QUESTIONS:
            source = "free"
        elif now["free_available"] and channel == "app" and not now["reward"]:
            source = "free" if now["intro"] else "open"
        if retry:  # asked for by name, so it never takes a paid question instead
            if channel != "app" or not now["free_retry"]:
                raise AskError("payment_required", 402)
            if free_once.same_birth(user_id, birth):
                raise AskError("same_birth", 409)
            source = "retry"
        if source == "free" and not now["free_available"]:
            raise AskError("payment_required", 402)
        if _running(user_id=user_id):
            raise AskError("in_progress", 409)
        if source in UNPAID_SOURCES and free_once.used_today_by_everyone() >= free_daily_limit():
            raise AskError("free_limit_today", 429)
        if _running() >= MAX_RUNNING:
            raise AskError("busy", 503)
    else:
        source = existing.source
    state, _ = claim_request(user_id, request_id, source)
    if state != "new":
        return "done" if state == "done" else "running"
    threading.Thread(target=_run, daemon=True,
                     args=(current_app._get_current_object(), user_id, request_id, birth, question, source, channel, history)).start()
    return "running"


def read(user_id: int, request_id: str) -> dict:
    """{"status": "running" | "done" | "failed", ...}. A failed question was not counted."""
    row = AskNowRequest.query.filter_by(user_id=user_id, request_id=request_id).first()
    if row is None:
        return {"status": "failed"}
    if row.status == "done":
        return {"status": "done", **json.loads(row.response_json)}
    stale = datetime.utcnow() - (row.updated_at or row.created_at) > STALE_PENDING
    return {"status": "failed" if stale else "running"}


def _generate(birth: dict, question: str, past_only: bool, short: bool = False, history: list = ()) -> dict:
    """One more try if the AI's answer breaks a rule (a made-up period, a future date in a past answer)."""
    started = time.monotonic()
    facts = asknow_desk.facts_for(birth, question, past_only, history)
    categories = get_active_category_names() or ["Other"]
    db.session.remove()  # no database connection is held while the AI writes
    if past_only:
        prompt = asknow_desk.build_now_prompt(facts, question, categories, short)
    else:
        prompt = asknow_desk.build_app_prompt(facts, question, categories, short, history)
    raw, _ = desk._complete(prompt, FIRST_TRY_SECONDS)
    out = None
    try:
        out = asknow_desk.result(raw, facts, categories, past_only)
        if asknow_desk.wrong_script(question, out["answer"]):
            raise ValueError("answer is not in the script of the question")
        return out
    except ValueError as exc:
        left = TOTAL_SECONDS - (time.monotonic() - started)
        if left < 30:
            if out:  # only the script is wrong: better than no answer
                return out
            raise
        logger.warning("ask question: second try (%s)", exc)
        try:
            raw, _ = desk._complete(prompt, left)
            return asknow_desk.result(raw, facts, categories, past_only)
        except Exception:
            if out:
                return out
            raise


def _count_and_store(user_id: int, request_id: str, source: str, channel: str, payload: dict, birth: dict) -> None:
    if source in ("free", "open"):
        # "app-own" is outside the challenge: no "did it match", no second try, not in its numbers.
        free_once.claim(user_id, "app-own" if source == "open" else channel, commit=False, birth=birth)
    elif source == "retry":
        free_once.use_retry(user_id)
    elif source != "reward" or not streak.use_reward(user_id):
        # Same order as get_active_pack: the newest pack that still has a question.
        pack = next((p for p in ChatPack.query.filter_by(user_id=user_id, status="success").order_by(ChatPack.id.desc())
                     .populate_existing().with_for_update() if p.remaining_questions() > 0), None)
        if pack is None:
            raise ValueError("no question left in the pack")
        pack.questions_used += 1
    row = AskNowRequest.query.filter_by(user_id=user_id, request_id=request_id).with_for_update().one()
    row.status = "done"
    row.response_json = json.dumps(payload, ensure_ascii=False)
    db.session.commit()


def _run(app, user_id: int, request_id: str, birth: dict, question: str, source: str, channel: str,
         history: list = ()) -> None:
    from routes.routes_chat import _emit_asknow_event

    started = time.monotonic()
    with app.app_context():
        _emit_asknow_event(event_name="asknow_question_submitted", source=source)
        try:
            past_only = source in FREE_SOURCES
            out = _generate(birth, question, past_only, short=channel == "app", history=() if past_only else history)
            category = out["concern_category"]
            payload = {"answer": out["answer"], "source": "free" if source in FREE_SOURCES else source, "retry": source == "retry", "asks_future": out.get("asks_future", False),
                       "suggested_report": suggested_report(category)}
            _count_and_store(user_id, request_id, source, channel, payload, birth)
        except Exception as exc:
            logger.error("ask question failed: %s", type(exc).__name__)
            db.session.rollback()
            release_request(user_id, request_id)
            reason = "timeout" if "Timeout" in type(exc).__name__ else "unknown"
            _emit_asknow_event(event_name="asknow_answer_failed", source=source, failure_reason=reason)
            return
        _emit_asknow_event(event_name="asknow_answer_delivered", source=source,
                           latency_ms=int((time.monotonic() - started) * 1000))
        record_intent_history(user_id=user_id, concern_category=category, source=source)
