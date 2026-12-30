"""Background AI answer for the owner-only Consult Desk.

A deep answer takes longer than gunicorn's 30 s request limit, so the request
only starts a thread and the page polls for the result. Jobs live in Redis (or
process memory without Redis) for one hour; nothing about the client is saved
to the database or logged.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid

from openai import BadRequestError, NotFoundError, OpenAI, PermissionDeniedError

from modules.consult_desk.prompt import parse_answer
from modules.reviews import rate_limit

logger = logging.getLogger("consult_desk")

DEFAULT_MODEL = "gpt-5.6-terra"
FALLBACK_MODEL = "gpt-5.6-luna"  # already live for paid reports and Ask Now
AI_TIMEOUT_SECONDS = 180
JOB_TTL_SECONDS = 3600

_client = None
_memory: dict = {}
_lock = threading.Lock()


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client


def _save(job_id: str, job: dict) -> None:
    redis = rate_limit._redis()
    if redis is not None:
        try:
            redis.setex(f"consult-desk:{job_id}", JOB_TTL_SECONDS, json.dumps(job))
            return
        except Exception:
            logger.warning("consult_desk redis write failed, using memory")
    now = time.time()
    with _lock:
        for k in [k for k, (_, exp) in _memory.items() if exp < now]:
            del _memory[k]
        _memory[job_id] = (job, now + JOB_TTL_SECONDS)


def get_job(job_id: str) -> dict | None:
    redis = rate_limit._redis()
    if redis is not None:
        try:
            raw = redis.get(f"consult-desk:{job_id}")
            if raw:
                return json.loads(raw)
        except Exception:
            logger.warning("consult_desk redis read failed, using memory")
    with _lock:
        job, expires = _memory.get(job_id, (None, 0))
    return job if expires > time.time() else None


def _complete(prompt: str, timeout: float = AI_TIMEOUT_SECONDS) -> tuple:
    """(content, model). Falls back to the model already in use if the better one is unavailable."""
    client = _get_client().with_options(timeout=timeout, max_retries=0)
    model = os.getenv("CONSULT_DESK_AI_MODEL") or DEFAULT_MODEL
    kwargs = {"messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}}
    try:
        res = client.chat.completions.create(model=model, **kwargs)
    except (NotFoundError, PermissionDeniedError, BadRequestError) as exc:
        if model == FALLBACK_MODEL:
            raise
        logger.warning("consult_desk model %s refused (%s), using %s", model, type(exc).__name__, FALLBACK_MODEL)
        model = FALLBACK_MODEL
        res = client.chat.completions.create(model=model, **kwargs)
    return res.choices[0].message.content or "", model


def _run(job_id: str, prompt: str, facts: dict, parse) -> None:
    started = time.monotonic()
    try:
        raw, model = _complete(prompt)
        job = {"status": "done", "answer": parse(raw, facts), "model": model}
    except Exception as exc:
        logger.error("consult_desk job failed: %s", type(exc).__name__)
        job = {"status": "failed", "error": type(exc).__name__}
    job["seconds"] = round(time.monotonic() - started)
    _save(job_id, job)


def _run_task(job_id: str, task) -> None:
    try:
        job = {"status": "done", "answer": task() or True}
    except Exception as exc:
        logger.error("consult_desk task failed: %s", type(exc).__name__)
        job = {"status": "failed", "error": type(exc).__name__}
    _save(job_id, job)


def start_task(task) -> str:
    """Run a slow call, like sending an email, outside the request; poll it like an AI job."""
    job_id = uuid.uuid4().hex
    _save(job_id, {"status": "running"})
    threading.Thread(target=_run_task, args=(job_id, task), daemon=True).start()
    return job_id


def start_job(prompt: str, facts: dict, parse=parse_answer) -> str:
    job_id = uuid.uuid4().hex
    _save(job_id, {"status": "running"})
    threading.Thread(target=_run, args=(job_id, prompt, facts, parse), daemon=True).start()
    return job_id
