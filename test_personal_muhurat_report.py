"""Vehicle purchase muhurat by Kundali (Rs99): evidence + PDF + wiring.

Run: python -m pytest -q test_personal_muhurat_report.py
"""
import os
import re
import tempfile
from datetime import date

import pytest

from modules.payments.baby_kundali_evidence import CHANDRA_BAD, TARA_BAD
from modules.payments.personal_muhurat_evidence import build_personal_muhurat_evidence

LUCKNOW = (26.8467, 80.9462)
START = date(2026, 12, 18)
SLUG = "vehicle_purchase_muhurat_report"


@pytest.fixture(scope="module")
def ev():
    return build_personal_muhurat_evidence("vehicle", "1988-07-21", "14:20", *LUCKNOW, start=START)


def test_window_is_60_days(ev):
    assert ev["product"] == SLUG
    assert len(ev["days"]) == 60
    assert ev["days"][0]["date"] == "2026-12-18"


def test_no_window_breaks_tara_or_chandra(ev):
    for d in ev["days"]:
        for w in d.get("windows") or []:
            assert w["tara"] not in TARA_BAD
            assert w["chandra"] not in CHANDRA_BAD


def test_top_five_are_good_days_and_sorted(ev):
    top = ev["top"]
    assert 1 <= len(top) <= 5
    assert [t["date"] for t in top] == sorted(t["date"] for t in top)
    by_date = {d["date"]: d for d in ev["days"]}
    assert all(by_date[t["date"]]["status"] != "avoid" for t in top)


def test_pdf_en_hi(ev):
    from pypdf import PdfReader
    from modules.payments.personal_muhurat_pdf import render_personal_muhurat_pdf
    with tempfile.TemporaryDirectory() as tmp:
        for lang in ("en", "hi"):
            out = render_personal_muhurat_pdf(ev, {"name": "Test", "dob": "1988-07-21", "tob": "14:20", "pob": "Lucknow"},
                                              lang, os.path.join(tmp, f"{lang}.pdf"))
            text = " ".join(p.extract_text() or "" for p in PdfReader(out).pages)
            assert "21-07-1988" in text
            assert not re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
            y, m, d = ev["top"][0]["date"].split("-")
            assert f"{d}-{m}-{y}" in text


BASE_ORDER = {"name": "Rahul", "email": "r@example.com", "phone": "9999999999", "dob": "1988-07-21", "tob": "14:20",
              "pob": "Lucknow", "latitude": 26.8467, "longitude": 80.9462}


def test_order_validation():
    from types import SimpleNamespace
    from modules.payments.order_service import OrderValidationError, validate_report_order_fields
    product = SimpleNamespace(generator="standard_v1", report_slug=SLUG)
    validate_report_order_fields(product, dict(BASE_ORDER))
    for bad in (dict(BASE_ORDER, latitude=0, longitude=0), {k: v for k, v in BASE_ORDER.items() if k != "tob"}):
        with pytest.raises(OrderValidationError):
            validate_report_order_fields(product, bad)


def test_wiring():
    src = open("tasks.py", encoding="utf-8").read()
    assert "route_personal_muhurat_report_generation(order_id)" in src
    mig = open("migrations/versions/e4b8c2d6f1a3_seed_vehicle_purchase_muhurat_report.py", encoding="utf-8").read()
    assert f'"{SLUG}", "Best Time to Buy a Vehicle as per Your Kundali", 99' in mig
    from config.pricing import PRODUCT_PRICES
    from modules.payments.purchase_measurement import ORIGINAL_REPORT_CATEGORIES
    assert PRODUCT_PRICES[SLUG] == 99
    assert ORIGINAL_REPORT_CATEGORIES[SLUG] == "self"


def test_router_generates_pdf_and_marks_ready(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from modules.payments import personal_muhurat_report as r
    order = SimpleNamespace(id=9, product=SLUG, name="Rahul", dob="1988-07-21", tob="14:20",
                            pob="Lucknow", latitude="26.8467", longitude="80.9462", language="hi",
                            report_stage="Pending", processing_started_at=None, pdf_url=None)
    monkeypatch.setattr(r, "Order", SimpleNamespace(query=SimpleNamespace(get=lambda _id: order)))
    monkeypatch.setattr(r, "db", SimpleNamespace(session=SimpleNamespace(commit=lambda: None)))
    sent = []
    monkeypatch.setattr(r, "deliver_generated_report", lambda oid, path, send_email_fn: sent.append((oid, path)))
    path = r.route_personal_muhurat_report_generation(9, reports_dir=str(tmp_path))
    assert order.report_stage == "Ready" and order.pdf_url == path and os.path.getsize(path) > 10000
    assert sent == [(9, path)]


@pytest.fixture(scope="module")
def pev():
    return build_personal_muhurat_evidence("property", "1985-03-09", "10:40", *LUCKNOW, start=START)


def test_property_kharmas_panchak_plan_and_bonus(pev):
    assert pev["product"] == "property_purchase_muhurat_report"
    by_date = {d["date"]: d for d in pev["days"]}
    assert by_date["2026-12-20"]["kharmas"] and not by_date["2027-01-20"]["kharmas"]
    assert not any(d["status"] == "best" and (d["kharmas"] or d["panchak"]) for d in pev["days"])
    plan = pev["plan"]
    reg = plan["registry"]
    assert "10:00" <= reg["window"]["start"] and reg["window"]["end"] <= "17:30"
    if plan["token"]:
        assert plan["token"]["date"] < reg["date"]
    if plan["possession"]:
        assert plan["possession"]["date"] > reg["date"]
    for k in ("bhoomi_pujan", "grah_pravesh"):
        assert 1 <= len(pev[k]) <= 3 and all(x["date"] > reg["date"] for x in pev[k])


def test_property_pdf_and_wiring(pev):
    from pypdf import PdfReader
    from modules.payments.personal_muhurat_pdf import render_personal_muhurat_pdf
    with tempfile.TemporaryDirectory() as tmp:
        out = render_personal_muhurat_pdf(pev, {"name": "T", "dob": "1985-03-09", "tob": "10:40", "pob": "Lucknow"},
                                          "hi", os.path.join(tmp, "hi.pdf"))
        text = " ".join(p.extract_text() or "" for p in PdfReader(out).pages)
        assert "09-03-1985" in text and not re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
    from config.pricing import PRODUCT_PRICES
    from modules.payments.personal_muhurat_evidence import PRODUCT_ACTIVITIES
    assert PRODUCT_PRICES["property_purchase_muhurat_report"] == 99
    assert PRODUCT_ACTIVITIES["property_purchase_muhurat_report"] == "property"
