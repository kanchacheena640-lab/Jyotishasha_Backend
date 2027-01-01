"""Anonymous numbers: a day, a name and a total. Enough to see where people stop."""
from datetime import datetime, timedelta

from sqlalchemy.dialects.postgresql import insert

from extensions import db
from modules.zodory.models import ZodoryCount

NAMES = {"start", "chart_ready", "match_done", "share_tap", "sample_open", "buy_tap", "bought", "question_sent",
         "answer_read", "notify_on", "challenge_open", "streak_day", "streak_earned",
         "web_big_three", "web_match", "web_store"}
DETAILS = {"", "atman", "maitri", "today", "prashna_10", "kama_report", "samvatsara_2027", "ardhanarishvara_report"}


def add(name, detail=None):
    detail = detail or ""
    if name not in NAMES or detail not in DETAILS:
        return
    row = insert(ZodoryCount).values(day=datetime.utcnow().date(), name=name, detail=detail, total=1)
    db.session.execute(row.on_conflict_do_update(index_elements=["day", "name", "detail"],
                                                 set_={"total": ZodoryCount.total + 1}))
    db.session.commit()


def summary(days=30):
    rows = ZodoryCount.query.filter(ZodoryCount.day > datetime.utcnow().date() - timedelta(days=days)).order_by(
        ZodoryCount.day.desc(), ZodoryCount.name)
    return {"days": [{"day": r.day.isoformat(), "name": r.name, "detail": r.detail, "total": r.total} for r in rows]}
