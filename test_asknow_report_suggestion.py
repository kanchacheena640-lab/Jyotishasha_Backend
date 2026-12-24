import os

import pytest
from flask import Flask

os.environ.setdefault("FCM_SERVICE_ACCOUNT_JSON", '{"project_id": "local-test"}')
os.environ.setdefault("DATABASE_URL", "sqlite://")

import routes.routes_chat as chat  # noqa: E402
from modules.services.asknow_report_suggestion import (
    _REPORT_BY_CATEGORY, DEFAULT_REPORT, suggested_report,
)


def test_unclassified_answer_suggests_nothing():
    assert suggested_report(None) is None
    assert suggested_report("") is None


def test_health_and_unknown_get_the_dasha_report():
    for c in ("Health & Mental Wellbeing", "Spiritual / Dosh / Remedies", "Other", "New one"):
        assert suggested_report(c) == DEFAULT_REPORT


def test_never_the_divorce_report():
    assert suggested_report("Marital Conflict / Divorce") == "problem_in_marriage_report"
    assert "divorce_possibility_report" not in _REPORT_BY_CATEGORY.values()


@pytest.mark.parametrize("path,answer_fn", [("free", "_answer_free"), ("pack", "_answer_pack")])
def test_both_routes_name_the_report_and_keep_the_answer(monkeypatch, path, answer_fn):
    monkeypatch.setattr(chat, "chat_engine", lambda birth, q: {"answer": "ok", "concern_category": "Property"})
    monkeypatch.setattr(chat, "has_free_quota", lambda uid: True)
    monkeypatch.setattr(chat, "use_free_quota", lambda uid: (True, None))
    monkeypatch.setattr(chat, "deduct_question", lambda uid: {"success": True, "remaining": 4, "pack_id": 1})
    monkeypatch.setattr(chat, "_emit_asknow_event", lambda **kw: None)
    monkeypatch.setattr(chat, "record_intent_history", lambda **kw: True)
    app = Flask(__name__)
    with app.test_request_context(json={"question": "q", "birth": {"name": "A"}}):
        response, status = getattr(chat, answer_fn)(1)
    body = response.get_json()
    assert status == 200
    assert body["suggested_report"] == "property_report"
    assert body["answer"] == {"answer": "ok"}
