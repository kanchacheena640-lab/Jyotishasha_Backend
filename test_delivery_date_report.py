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
