"""The owner's correct / incorrect marks on the rule-based summary.

Each mark keeps which rules made the statement, so weak rules can be found and
corrected later. No name, birth detail or question is stored; reading_id is a
random id the page makes for each summary.
"""
from __future__ import annotations

import re
from datetime import datetime

from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError

from extensions import db
from modules.consult_desk.summary import AREAS

KINDS = ("issue", "good")
MAX_RULES = 20


class ConsultDeskMark(db.Model):
    __tablename__ = "consult_desk_marks"

    id = db.Column(db.Integer, primary_key=True)
    reading_id = db.Column(db.String(32), nullable=False)
    area = db.Column(db.String(20), nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    correct = db.Column(db.Boolean, nullable=False)
    strong = db.Column(db.Boolean, nullable=False)
    rules = db.Column(db.Text, nullable=False)  # space-separated codes, "-" for the ones that point to trouble
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("reading_id", "area", name="uq_consult_desk_marks_reading_area"),)


def parse_mark(data) -> dict | None:
    """Checked mark, or None. `correct` None means: remove the mark."""
    if not isinstance(data, dict):
        return None
    reading_id, area, kind = (str(data.get(k) or "") for k in ("reading_id", "area", "kind"))
    correct, rules = data.get("correct"), data.get("rules")
    if not re.fullmatch(r"[0-9a-f]{32}", reading_id) or area not in AREAS or kind not in KINDS:
        return None
    if correct not in (True, False, None) or not isinstance(rules, list) or len(rules) > MAX_RULES:
        return None
    if not all(isinstance(r, str) and re.fullmatch(r"[+-][A-Za-z0-9._]{1,40}", r) for r in rules):
        return None
    return {"reading_id": reading_id, "area": area, "kind": kind, "correct": correct,
            "strong": data.get("strong") is True, "rules": " ".join(rules)}


def save_mark(mark: dict) -> None:
    key = {"reading_id": mark["reading_id"], "area": mark["area"]}
    if mark["correct"] is None:
        ConsultDeskMark.query.filter_by(**key).delete()
        db.session.commit()
        return
    if not ConsultDeskMark.query.filter_by(**key).update(mark):
        db.session.add(ConsultDeskMark(**mark))
    try:
        db.session.commit()
    except IntegrityError:  # two quick taps: the other one inserted first
        db.session.rollback()
        ConsultDeskMark.query.filter_by(**key).update(mark)
        db.session.commit()


def tally() -> dict:
    """{"total", "correct", "rows": {"issue.career": [correct, total]}}"""
    rows = db.session.query(
        ConsultDeskMark.kind, ConsultDeskMark.area, func.count(),
        func.sum(case((ConsultDeskMark.correct.is_(True), 1), else_=0)),
    ).group_by(ConsultDeskMark.kind, ConsultDeskMark.area).all()
    return {"total": sum(r[2] for r in rows), "correct": sum(int(r[3]) for r in rows),
            "rows": {f"{r[0]}.{r[1]}": [int(r[3]), r[2]] for r in rows}}
