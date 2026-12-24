"""Mahadasha-Antardasha phase report (Rs99): evidence + PDF + wiring.

Run: python -m pytest -q test_dasha_phase_report.py
"""
import os
import re
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from full_kundali_api import calculate_full_kundali
from modules.dasha_phase import texts
from modules.dasha_phase.evidence import (
    DASHA_YEARS, PRODUCT_SLUG, Chart, build_dasha_phase_evidence, periods, pick_period, sub_periods,
)
from modules.dasha_phase.pdf import build_context, render_dasha_phase_pdf

BIRTH = {"dob": "1995-08-21", "tob": "14:35", "lat": 26.85, "lon": 80.95}
TODAY = date(2026, 12, 24)
PERSON = {"name": "Asha", "dob": "1995-08-21", "tob": "14:35", "pob": "Lucknow"}


@pytest.fixture(scope="module")
def kundali():
    return calculate_full_kundali(name="Asha", language="en", **BIRTH)


@pytest.fixture(scope="module")
def ev(kundali):
    return build_dasha_phase_evidence(kundali, BIRTH["lat"], BIRTH["lon"], TODAY)


def test_phase_is_the_one_running_on_the_order_day(ev, kundali):
    assert ev["start"] <= TODAY < ev["end"] and not ev["upcoming"]
    assert (ev["maha"], ev["antar"]) == ("Saturn", "Saturn")
    assert ev["next"]["start"] == ev["end"]


def test_last_thirty_days_sell_the_next_phase(kundali):
    rows = periods(kundali)
    i = pick_period(rows, TODAY)
    end = rows[i]["end"]
    assert pick_period(rows, end - timedelta(days=31)) == i
    assert pick_period(rows, end - timedelta(days=30)) == i + 1
    assert pick_period(rows, end) == i + 1
    soon = build_dasha_phase_evidence(kundali, BIRTH["lat"], BIRTH["lon"], end - timedelta(days=10))
    assert soon["upcoming"] and soon["start"] == end
    assert soon["steps"][0]["months"][0]["from"] == end


def test_sub_periods_fill_the_phase_in_vimshottari_order(ev):
    subs = sub_periods("Saturn", ev["start"], ev["end"])
    assert [s["lord"] for s in subs][:3] == ["Saturn", "Mercury", "Ketu"]
    assert subs[0]["start"] == ev["start"] and subs[-1]["end"] == ev["end"]
    assert all(a["end"] == b["start"] for a, b in zip(subs, subs[1:]))
    assert sum(DASHA_YEARS.values()) == 120


def test_months_cover_every_remaining_day_once(ev):
    days = []
    for step in ev["steps"]:
        for m in step["months"]:
            assert m["from"].month == m["to"].month
            days += [m["from"] + timedelta(days=n) for n in range((m["to"] - m["from"]).days + 1)]
            for a, b in m["good"] + m["care"]:
                assert m["from"] <= a <= b <= m["to"]
    assert days == [TODAY + timedelta(days=n) for n in range((ev["end"] - TODAY).days)]


def test_houses_are_counted_from_the_ascendant(kundali):
    chart = Chart(kundali)
    for p in kundali["Planets" if "Planets" in kundali else "planets"]:
        if p["name"] in DASHA_YEARS:
            assert chart.house(p["name"]) == p["house"]
    assert sorted(h for p in DASHA_YEARS for h in chart.rules(p)) == list(range(1, 13))


def _all_pairs(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _all_pairs(v)
    elif isinstance(x, tuple) and len(x) == 4:
        yield x[:2]
        yield x[2:]
    elif isinstance(x, tuple) and x and isinstance(x[0], tuple):
        for v in x:
            yield from _all_pairs(v)
    elif isinstance(x, tuple):
        yield x


def test_texts_are_complete_and_never_mixed():
    n = 0
    for table in (texts.PLANETS, texts.HOUSES, texts.AREAS, texts.AREA_NAMES, texts.LEVEL_NAMES, texts.QUALITY):
        for en, hi in _all_pairs(table):
            n += 1
            assert en and not re.search(r"[ऀ-ॿ]", en), en
            assert hi and not re.search(r"[A-Za-z]", hi), hi
            assert "—" not in en + hi
    assert n > 160


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_pdf_in_one_language(ev, lang, tmp_path):
    from pypdf import PdfReader
    name = "आशा" if lang == "hi" else "Asha"
    ctx = build_context(ev, {**PERSON, "name": name, "pob": name}, lang)
    words = str({k: v for k, v in ctx.items() if k not in ("t", "fonts", "site", "lang", "is_sample")})
    words = re.sub(r"'[a-z_]+':|None|True|False|\\x\w\w", "", words)
    assert not re.search(r"[ऀ-ॿ]" if lang == "en" else r"[A-Za-z]", words)
    path = render_dasha_phase_pdf(ev, PERSON, lang, str(tmp_path / "r.pdf"))
    pages = PdfReader(path).pages
    text = " ".join(p.extract_text() or "" for p in pages)
    assert len(pages) >= 5 and "21-08-1995" in text
    assert not re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)


def test_order_validation():
    from modules.payments.order_service import OrderValidationError, validate_report_order_fields
    product = SimpleNamespace(generator="standard_v1", report_slug=PRODUCT_SLUG)
    order = {**PERSON, "email": "a@example.com", "phone": "9999999999", "latitude": 26.85, "longitude": 80.95}
    validate_report_order_fields(product, dict(order))
    for bad in ({**order, "latitude": 0, "longitude": 0}, {k: v for k, v in order.items() if k != "tob"}):
        with pytest.raises(OrderValidationError):
            validate_report_order_fields(product, bad)


def test_wiring():
    from config.google_play_report_products import accepted_report_product_ids
    from config.pricing import PRODUCT_PRICES
    from modules.payments.purchase_measurement import ORIGINAL_REPORT_CATEGORIES
    assert "route_dasha_phase_report_generation(order_id)" in open("tasks.py", encoding="utf-8").read()
    mig = open("migrations/versions/c5d9f2a7e1b4_seed_dasha_phase_report.py", encoding="utf-8").read()
    assert f'"{PRODUCT_SLUG}", "Mahadasha-Antardasha Phase Report", 99' in mig
    assert PRODUCT_PRICES[PRODUCT_SLUG] == 99 and ORIGINAL_REPORT_CATEGORIES[PRODUCT_SLUG] == "self"
    # Sold in the app with the Rs99 Play product that already exists.
    assert "reports99" in accepted_report_product_ids(PRODUCT_SLUG, 99, "standard_v1")


def test_router_generates_pdf_for_the_order_day(monkeypatch, tmp_path):
    from modules.dasha_phase import report as r
    # 20:00 UTC on the 23rd is already the 24th in India.
    order = SimpleNamespace(id=9, product=PRODUCT_SLUG, name="Asha", dob="1995-08-21", tob="14:35", pob="Lucknow",
                            latitude="26.85", longitude="80.95", language="hi", report_stage="Pending",
                            created_at=datetime(2026, 12, 23, 20, 0), processing_started_at=None, pdf_url=None)
    assert r.order_day(order) == TODAY
    monkeypatch.setattr(r, "Order", SimpleNamespace(query=SimpleNamespace(get=lambda _id: order)))
    monkeypatch.setattr(r, "db", SimpleNamespace(session=SimpleNamespace(commit=lambda: None)))
    sent = []
    monkeypatch.setattr(r, "deliver_generated_report", lambda oid, path, send_email_fn: sent.append((oid, path)))
    path = r.route_dasha_phase_report_generation(9, reports_dir=str(tmp_path))
    assert order.report_stage == "Ready" and order.pdf_url == path and os.path.getsize(path) > 10000
    assert sent == [(9, path)]
