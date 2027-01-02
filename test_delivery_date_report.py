"""Best Baby Delivery Date & Time report: evidence + PDF.

Run: python -m pytest -q test_delivery_date_report.py
"""
import json
import os
import re
import tempfile
from datetime import date

import pytest

from modules.payments.baby_kundali_evidence import CHANDRA_BAD, GAND_MOOL, NAKSHATRAS, TARA_BAD
from modules.payments.delivery_date_evidence import build_delivery_date_evidence

LUCKNOW = (26.8467, 80.9462)
START = date(2026, 12, 17)


@pytest.fixture(scope="module")
def ev():
    return build_delivery_date_evidence("1996-04-12", "08:15", *LUCKNOW, start=START)


def test_window_is_90_days(ev):
    assert len(ev["days"]) == 90
    assert ev["start"] == "2026-12-17" and ev["end"] == "2027-03-16"
    assert sum(ev["counts"].values()) == 90


def test_no_window_breaks_mother_or_baby_rules(ev):
    for d in ev["days"]:
        for w in d["windows"]:
            assert NAKSHATRAS[w["nak"]] not in GAND_MOOL
            assert w["tara"] not in TARA_BAD
            assert w["chandra"] not in CHANDRA_BAD
            assert w["score"] >= 1


def test_best_days_are_website_muhurat_days(ev):
    for d in ev["days"]:
        if d["status"] == "best":
            assert d["site_score"] >= 4 and d["windows"] and not d["tithi_bad"] and not d["nak_bad"]


def test_top_five_sorted_and_cover_first_month(ev):
    top = ev["top"]
    assert len(top) == 5
    assert [t["date"] for t in top] == sorted(t["date"] for t in top)
    assert all(t["status"] in ("best", "ok") for t in top)
    assert (date.fromisoformat(top[0]["date"]) - START).days < 30


def test_rule_files_use_engine_nakshatra_names():
    for name in ("childbirth", "gold", "travel"):
        r = json.load(open(os.path.join("rules", f"{name}.json"), encoding="utf-8"))
        for n in r.get("allowed_nakshatras", []) + r.get("avoid_nakshatras", []):
            assert n in NAKSHATRAS, (name, n)
    cb = json.load(open("rules/childbirth.json", encoding="utf-8"))
    assert not set(cb["allowed_nakshatras"]) & GAND_MOOL


def test_pdf_en_hi(ev):
    from pypdf import PdfReader
    from modules.payments.delivery_date_pdf import render_delivery_date_pdf
    with tempfile.TemporaryDirectory() as tmp:
        for lang in ("en", "hi"):
            out = render_delivery_date_pdf(ev, {"name": "Test", "dob": "1996-04-12", "tob": "08:15", "pob": "Lucknow"},
                                           lang, os.path.join(tmp, f"{lang}.pdf"))
            text = " ".join(p.extract_text() or "" for p in PdfReader(out).pages)
            assert "12-04-1996" in text
            assert not re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
            d, m, y = ev["top"][0]["date"].split("-")[::-1]
            assert f"{d}-{m}-{y}" in text


BASE_ORDER = {"name": "Priya", "email": "p@example.com", "phone": "9999999999", "tob": "08:15",
              "pob": "Lucknow", "latitude": 26.8467, "longitude": 80.9462}


def test_order_validation():
    from types import SimpleNamespace
    from modules.payments.order_service import OrderValidationError, validate_report_order_fields
    product = SimpleNamespace(generator="standard_v1", report_slug="baby_delivery_date_report")
    validate_report_order_fields(product, dict(BASE_ORDER, dob="1996-04-12"))
    for bad in (dict(BASE_ORDER, dob="2020-01-01"), dict(BASE_ORDER, dob="1996-04-12", latitude=0, longitude=0),
                {k: v for k, v in dict(BASE_ORDER, dob="1996-04-12").items() if k != "tob"}):
        with pytest.raises(OrderValidationError):
            validate_report_order_fields(product, bad)


def test_wiring():
    src = open("tasks.py", encoding="utf-8").read()
    assert 'if product == "baby_delivery_date_report":' in src
    assert "route_delivery_date_report_generation(order_id)" in src
    mig = open("migrations/versions/d1e7a3c9b5f2_seed_baby_delivery_date_report.py", encoding="utf-8").read()
    assert '"baby_delivery_date_report", "Best Baby Delivery Date & Time Report", 199' in mig
    from config.pricing import PRODUCT_PRICES
    from modules.payments.purchase_measurement import ORIGINAL_REPORT_CATEGORIES
    assert PRODUCT_PRICES["baby_delivery_date_report"] == 199
    assert ORIGINAL_REPORT_CATEGORIES["baby_delivery_date_report"] == "self"


def test_router_generates_pdf_and_marks_ready(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from modules.payments import delivery_date_report as r
    order = SimpleNamespace(id=7, product="baby_delivery_date_report", name="Priya", dob="1996-04-12", tob="08:15",
                            pob="Lucknow", latitude="26.8467", longitude="80.9462", language="hi",
                            report_stage="Pending", processing_started_at=None, pdf_url=None, partner_payload=None)
    monkeypatch.setattr(r, "Order", SimpleNamespace(query=SimpleNamespace(get=lambda _id: order)))
    monkeypatch.setattr(r, "db", SimpleNamespace(session=SimpleNamespace(commit=lambda: None)))
    sent = []
    monkeypatch.setattr(r, "deliver_generated_report", lambda oid, path, send_email_fn: sent.append((oid, path)))
    path = r.route_delivery_date_report_generation(7, reports_dir=str(tmp_path))
    assert order.report_stage == "Ready" and order.pdf_url == path and os.path.getsize(path) > 10000
    assert sent == [(7, path)]


# ---------------- delivery month + rajyog ----------------

@pytest.fixture(scope="module")
def ev_month():
    return build_delivery_date_evidence("1996-04-12", "08:15", *LUCKNOW, start=START, month="2027-06")


def test_chosen_month_fills_the_top_dates_first(ev_month):
    from modules.payments.delivery_date_evidence import TOP_DATES
    assert ev_month["start"] == "2027-05-02" and len(ev_month["days"]) == 90
    inside = [d for d in ev_month["days"] if d["date"].startswith("2027-06") and d["status"] in ("best", "ok")]
    top_inside = [d for d in ev_month["top"] if d["date"].startswith("2027-06")]
    assert len(ev_month["top"]) == TOP_DATES
    assert len(top_inside) == min(TOP_DATES, len(inside))
    assert [t["date"] for t in ev_month["top"]] == sorted(t["date"] for t in ev_month["top"])


def _day(iso, status="best", total=5):
    return {"date": iso, "status": status, "total": total}


def test_month_gap_is_filled_with_the_nearest_best_dates():
    from modules.payments.delivery_date_evidence import _top_for_month
    days = [_day("2027-01-02", total=9), _day("2027-01-30"), _day("2027-02-10", "ok"), _day("2027-02-11"),
            _day("2027-02-20", "avoid"), _day("2027-03-02"), _day("2027-03-20", total=9), _day("2027-02-28", "ok")]
    assert [d["date"] for d in _top_for_month(days, "2027-02")] == [
        "2027-01-30", "2027-02-10", "2027-02-11", "2027-02-28", "2027-03-02"]


def test_month_validation():
    from modules.payments.delivery_date_evidence import parse_delivery_month
    today = date(2027, 1, 2)
    assert parse_delivery_month(None, today) is None and parse_delivery_month("", today) is None
    assert parse_delivery_month("2027-01", today) == "2027-01"
    assert parse_delivery_month("2027-10", today) == "2027-10"
    for bad in ("2026-12", "2027-11", "2027-13", "02-2027", "2027-02-01", 202702, ["2027-02"]):
        with pytest.raises(ValueError):
            parse_delivery_month(bad, today)


def test_order_stores_only_a_valid_month():
    from types import SimpleNamespace
    from modules.payments.order_service import OrderValidationError, validate_report_order_fields
    product = SimpleNamespace(generator="standard_v1", report_slug="baby_delivery_date_report")
    order = dict(BASE_ORDER, dob="1996-04-12")
    month = date.today().strftime("%Y-%m")
    assert validate_report_order_fields(product, dict(order, delivery_month=month)) == {"delivery_month": month}
    assert validate_report_order_fields(product, order) is None
    with pytest.raises(OrderValidationError):
        validate_report_order_fields(product, dict(order, delivery_month="2020-01"))
    other = SimpleNamespace(generator="standard_v1", report_slug="career_report")
    assert validate_report_order_fields(other, dict(order, delivery_month="2020-01")) is None


def _chart(lagna, **signs):
    base = dict(Sun="Aries", Moon="Aries", Mars="Aries", Mercury="Aries", Jupiter="Aries", Venus="Aries", Saturn="Aries")
    return {"Lagna": {"sign": lagna}, **{p: {"sign": s} for p, s in {**base, **signs}.items()}}


def test_rajyog_rules():
    from modules.payments.delivery_date_yogas import rajyogas
    kinds = lambda c: {(y["kind"], frozenset(y["planets"])) for y in rajyogas(c)}
    # Cancer lagna: Jupiter exalted in the 1st = Hamsa; Mars rules 5 and 10 and is strong in the 10th
    got = kinds(_chart("Cancer", Jupiter="Cancer", Mars="Aries", Sun="Gemini", Moon="Gemini", Venus="Gemini",
                       Mercury="Gemini", Saturn="Gemini"))
    assert ("mahapurush", frozenset(["Jupiter"])) in got
    assert ("mahapurush", frozenset(["Mars"])) in got and ("yogakaraka", frozenset(["Mars"])) in got
    # Aries lagna: Moon (4th) and Sun (5th) together in the 9th; the same pair in the 12th does not count
    rest = dict(Mars="Gemini", Mercury="Gemini", Jupiter="Gemini", Venus="Gemini", Saturn="Gemini")
    pair = ("kendra_trikona", frozenset(["Sun", "Moon"]))
    assert pair in kinds(_chart("Aries", Sun="Sagittarius", Moon="Sagittarius", **rest))
    assert pair not in kinds(_chart("Aries", Sun="Pisces", Moon="Pisces", **rest))
    # sign exchange counts, a debilitated planet does not
    assert pair in kinds(_chart("Aries", Sun="Cancer", Moon="Leo", **rest))
    assert pair not in kinds(_chart("Aries", Sun="Libra", Moon="Libra", **rest))


def test_month_pdf_en_hi(ev_month):
    from pypdf import PdfReader
    from modules.payments.delivery_date_pdf import render_delivery_date_pdf
    with tempfile.TemporaryDirectory() as tmp:
        for lang in ("en", "hi"):
            out = render_delivery_date_pdf(ev_month, {"name": "Test", "dob": "1996-04-12", "tob": "08:15", "pob": "Lucknow"},
                                           lang, os.path.join(tmp, f"{lang}.pdf"))
            text = " ".join(p.extract_text() or "" for p in PdfReader(out).pages)
            assert "2027" in text and (lang == "hi" or ("June 2027" in text and "Rajyog" in text))
