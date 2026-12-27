"""Inner Sky: card rules, choice, month and routes. No database server and no network."""
import json
import os
import re
from datetime import date, datetime, timedelta

os.environ.setdefault("FCM_SERVICE_ACCOUNT_JSON", '{"project_id": "local-test"}')
os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

import routes.routes_inner_sky as routes
from config.google_play_products import GOOGLE_PLAY_PRODUCT_TO_PLAN
from extensions import db
from full_kundali_api import calculate_full_kundali
from modules.entitlement.plan_access_policy import resolve_accessible_segments
from modules.inner_sky import check, member
from modules.inner_sky.chain import chain_view
from modules.inner_sky.chain_texts import TEXTS as CHAIN_TEXTS
from modules.inner_sky.moon_days import TEXTS as MOON_TEXTS, moon_days
from modules.inner_sky.month import PATH_HOUSE, TEXTS, month_view
from modules.models_chat_pack import ChatPack
from modules.models_premium_subscription import CurrentEntitlement

TODAY = date(2026, 12, 24)
LATIN, DEVANAGARI = re.compile("[A-Za-z]"), re.compile("[\u0900-\u097f]")
BIRTHS = [("1995-08-21", "14:35"), ("1988-02-03", "05:10"), ("2001-11-30", "23:48"), ("1979-06-15", "09:20"),
          ("1992-04-09", "18:02"), ("1984-09-27", "02:33"), ("1999-01-18", "12:15"), ("1971-12-05", "07:41")]


@pytest.fixture(scope="module")
def charts():
    return [(calculate_full_kundali(name="", dob=d, tob=t, lat=26.85, lon=80.95, language="en"), date.fromisoformat(d))
            for d, t in BIRTHS]


def test_every_card_has_a_rule_and_clean_text():
    source = open(check.__file__, encoding="utf-8").read()
    assert len(check.CARDS) == 52
    for i, c in check.CARDS.items():
        assert f'"{i}"' in source, i
        fields = re.compile(r"\{\w\}")
        assert not DEVANAGARI.search(c["en"]) and not LATIN.search(fields.sub("", c["hi"]))
        assert set(fields.findall(c["en"])) == set(fields.findall(c["hi"]))


def test_no_fear_words():
    text = json.dumps([check.CARDS, TEXTS, MOON_TEXTS, CHAIN_TEXTS], ensure_ascii=False).lower()
    for word in ("death", "disease", "illness", "divorce", "pregnan", "jail", "मृत्यु", "बीमारी", "तलाक", "जेल", "गर्भ"):
        assert word not in text


def test_check_is_stable_balanced_and_in_two_languages(charts):
    for kundali, born in charts:
        r = check.run_check(kundali, born, TODAY)
        assert r == check.run_check(kundali, born, TODAY)
        assert r["quiet"] == (not r["cards"]) and (r["quiet"] or 3 <= len(r["cards"]) <= 6)
        ids = [c["id"] for c in r["cards"]]
        assert len(set(ids)) == len(ids)
        assert sum(check.CARDS[i]["tier"] == "supporting" for i in ids) <= 2
        for pair in check._SAME:
            assert len(pair & set(ids)) <= 1
        assert date.fromisoformat(r["next_change"]) > TODAY
        for c in r["cards"]:
            for t in (c["text"], c["why"]):
                assert "{" not in t["en"] + t["hi"]
                assert not DEVANAGARI.search(t["en"]) and not LATIN.search(t["hi"])


def test_most_charts_get_cards(charts):
    assert sum(not check.run_check(k, b, TODAY)["quiet"] for k, b in charts) >= 6


def test_a_quiet_chart_says_so(charts, monkeypatch):
    monkeypatch.setattr(check, "find", lambda f, base=None: {})
    kundali, born = charts[0]
    r = check.run_check(kundali, born, TODAY)
    assert r["quiet"] and r["cards"] == []


def test_transit_start_survives_a_retrograde_break(charts):
    class Fake(check.Sky):
        def longitude(self, planet, day):
            # in Pisces since April 2025 but back in Aquarius for ten weeks
            back = date(2025, 9, 1) <= day <= date(2025, 11, 10)
            return 335.0 if day >= date(2025, 4, 1) and not back else 325.0

    kundali, born = charts[0]
    f = check.Facts(kundali, born, TODAY, Fake())
    since = f.acting_since("Saturn", 1, 11, inside=True)
    assert date(2025, 4, 1) <= since <= date(2025, 4, 8)


def test_month(charts):
    kundali, born = charts[0]
    r = month_view(kundali, born, TODAY)
    assert set(r["paths"]) == set(PATH_HOUSE) == {c["path"] for c in check.CARDS.values()}
    assert all(TODAY.isoformat() <= d <= "2027-01-22" for d in r["good_days"])
    assert any(d > "2026-12-31" for d in r["good_days"])
    for levels in TEXTS.values():
        for variants in levels.values():
            assert len(variants) == 2
            for en, hi in variants:
                assert not DEVANAGARI.search(en) and not LATIN.search(hi)


def test_chain_texts_are_complete_and_in_one_language():
    assert set(CHAIN_TEXTS) == set(PATH_HOUSE)
    for tones in CHAIN_TEXTS.values():
        assert set(tones) == {"good", "mid", "slow"}
        for variants in tones.values():
            assert len({title for title, _, _ in variants}) == len(variants) == 3
            for en, hi in (pair for v in variants for pair in v):
                assert en and hi and not DEVANAGARI.search(en) and not LATIN.search(hi)


def test_chain_has_real_dates_and_hides_the_rest_from_non_members(charts):
    end = TODAY + timedelta(days=90)
    for kundali, born in charts[:4]:
        for path in PATH_HOUSE:
            full = chain_view(kundali, born, TODAY, path, True)
            free = chain_view(kundali, born, TODAY, path, False)
            dates = [t["date"] for t in full["turns"]]
            assert dates == sorted(dates) and all(TODAY.isoformat() < d <= end.isoformat() for d in dates)
            assert full["good_count"] == len(full["good_days"]) > 0
            assert free["turns"] == [{"date": t["date"], "title": t["title"]} for t in full["turns"]]
            assert "good_days" not in free and free["now"] == full["now"] and free["good_count"] == full["good_count"]
            for t in full["turns"]:
                assert not DEVANAGARI.search(t["why"]["en"]) and not LATIN.search(t["why"]["hi"])
                assert "{" not in t["why"]["en"] + t["why"]["hi"]


def test_a_shown_turn_stays_the_same_until_it_is_over(charts):
    kundali, born = charts[0]
    before = chain_view(kundali, born, TODAY, "money", True)["turns"]
    for later in (1, 9, 40):  # also over the end of the month and the year
        day = TODAY + timedelta(days=later)
        after = chain_view(kundali, born, day, "money", True)["turns"]
        assert [t for t in before if t["date"] > day.isoformat()] == after[:sum(t["date"] > day.isoformat() for t in before)]


def test_moon_days_name_the_day_the_moon_moves_on(charts):
    kundali, born = charts[0]
    now = month_view(kundali, born, TODAY)["now"]
    assert 1 <= (date.fromisoformat(now["changes"]) - TODAY).days <= 3
    assert set(MOON_TEXTS) == set(range(1, 13))
    for variants in MOON_TEXTS.values():
        assert len(variants) == 2
        for en, hi in variants:
            assert not DEVANAGARI.search(en) and not LATIN.search(hi)
    # Moon in Aries for two more days, birth Moon in Pisces: the second house.
    r = moon_days(11, TODAY, lambda d: (0 if d < date(2026, 12, 26) else 1, 0))
    assert r["changes"] == "2026-12-26" and r["text"]["en"] in [en for en, _ in MOON_TEXTS[2]]


def test_products_open_every_section():
    for product in ("jyotishasha.innersky.monthly", "jyotishasha.innersky.yearly"):
        assert len(resolve_accessible_segments(GOOGLE_PLAY_PRODUCT_TO_PLAN[product], None)) == 6


@pytest.fixture
def client(monkeypatch):
    app = Flask(__name__)
    app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", JWT_SECRET_KEY="x" * 32)
    db.init_app(app)
    JWTManager(app)
    app.register_blueprint(routes.routes_inner_sky)
    monkeypatch.setattr(routes, "_today", lambda: TODAY)
    monkeypatch.setattr("modules.subscription.dual_write_adapter.resolve_profile_id_from_account_user_id", lambda u: 7)
    with app.app_context():
        for model in (CurrentEntitlement, ChatPack):
            model.__table__.create(db.engine)
        c = app.test_client()
        head = {"Authorization": f"Bearer {create_access_token(identity='3')}"}
        yield lambda url, birth, h=head, **more: c.post(url, json={"birth": birth, **more}, headers=h)


BIRTH = {"dob": "1995-08-21", "tob": "14:35", "lat": 26.85, "lng": 80.95}


def test_check_route(client):
    assert client("/api/inner-sky/check", BIRTH, {}).status_code == 401
    assert client("/api/inner-sky/check", {**BIRTH, "tob": ""}).status_code == 400
    assert client("/api/inner-sky/check", {**BIRTH, "dob": "2012-01-01"}).get_json() == {"error": "under_age"}
    assert client("/api/inner-sky/check", BIRTH).get_json()["phase"]


def _entitle(plan, status="ACTIVE"):
    db.session.add(CurrentEntitlement(profile_id=7, plan=plan, status=status,
                                      subscription_expires_at=datetime.utcnow() + timedelta(days=20)))
    db.session.commit()


def test_chain_route(client):
    url = "/api/inner-sky/chain"
    assert client(url, BIRTH, {}, path="money").status_code == 401
    assert client(url, BIRTH).status_code == client(url, BIRTH, path="health").status_code == 400
    assert client(url, {**BIRTH, "dob": "2012-01-01"}, path="money").get_json() == {"error": "under_age"}
    free = client(url, BIRTH, path="money").get_json()
    assert free["member"] is False and all(set(t) == {"date", "title"} for t in free["turns"])
    _entitle("INNER_SKY_MONTHLY")
    full = client(url, BIRTH, path="money").get_json()
    assert full["member"] is True and full["good_days"] and all(t["do"]["hi"] for t in full["turns"])


def test_member_route_is_for_members(client):
    assert client("/api/inner-sky/member", BIRTH).status_code == 403


def test_member_gets_five_questions_once_in_thirty_days(client):
    _entitle("INNER_SKY_MONTHLY")
    first = client("/api/inner-sky/member", BIRTH).get_json()
    assert first["member"] and first["questions"] == 5 and len(first["paths"]) == 6
    assert client("/api/inner-sky/member", BIRTH).get_json()["questions"] == 5
    assert ChatPack.query.count() == 1
    pack = ChatPack.query.first()
    pack.created_at = datetime.utcnow() - timedelta(days=31)
    db.session.commit()
    client("/api/inner-sky/member", BIRTH)
    assert ChatPack.query.count() == 2


def test_trial_and_older_plans_get_the_month_but_no_questions(client):
    _entitle("GOLD_MONTHLY")
    assert client("/api/inner-sky/member", BIRTH).get_json()["questions"] == 0
