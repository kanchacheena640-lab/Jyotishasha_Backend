"""numerology_v1: paid Order -> AI narrative -> PDF -> email.

Mirrors modules/focused_reports/paid_report_router.py's lifecycle:
Processing -> generate -> PDF -> Ready -> deliver_generated_report() -> Failed on error.
"""
from __future__ import annotations

import os
import re
from datetime import datetime

from extensions import db
from models import Order
from email_utils import send_email
from modules.ai_report_engine.openai_executor import OpenAIExecutor
from modules.payments.report_delivery_service import deliver_generated_report
from modules.payments.report_i18n_labels import get_label
from modules.payments.report_product_registry import ReportProduct
from app_config import JYOTISHASHA_PLAY_STORE_URL, JYOTISHASHA_APP_STORE_URL

from .numbers import full_profile
from .prompt import build_prompt, section_headings, MONTHS, WEEKDAYS, FIT_WORDS
from .couple import COUPLE_FOCUS, COUPLE_SLUG, couple_profiles, couple_pdf_extras
from .topics import DEFAULT_FOCUS, focus_title, month_themes, normalize_focus, order_focus

NUMEROLOGY_GENERATOR = "numerology_v1"
NUMEROLOGY_SLUG = "numerology_report"

SUBTITLE = {"en": "Mulank, Bhagyank and Personal Year {year} read together",
            "hi": "मूलांक, भाग्यांक और {year} का व्यक्तिगत वर्ष अंक, एक साथ"}
CARD_LABELS = {
    "en": ("Mulank", "Bhagyank", "Personal Year {year}"),
    "hi": ("मूलांक", "भाग्यांक", "{year} का व्यक्तिगत वर्ष अंक"),
}
CARD_DETAILS = {
    "en": ("From your birth day: your everyday nature", "From your full date of birth: your life direction",
           "From your birth day, month and {year}: the year's theme"),
    "hi": ("जन्म के दिन से: रोज़मर्रा का स्वभाव", "पूरी जन्म तारीख से: जीवन की दिशा",
           "जन्म के दिन, महीने और {year} से: साल की थीम"),
}
DISCLAIMER = {
    "en": ("Numerology is a framework for self-reflection. This report does not guarantee or predict any specific "
           "outcome in career, money, health or relationships. Important decisions should be based on your real "
           "circumstances and, where needed, professional advice."),
    "hi": ("अंक ज्योतिष आत्म-चिंतन का एक नज़रिया है। यह रिपोर्ट करियर, पैसे, स्वास्थ्य या रिश्तों में किसी निश्चित "
           "परिणाम की भविष्यवाणी या गारंटी नहीं देती। महत्वपूर्ण फ़ैसले अपनी वास्तविक परिस्थितियों और ज़रूरत हो तो "
           "पेशेवर सलाह के आधार पर लें।"),
}
_BANNED = re.compile(r"100\s*%|will definitely|\bAI\b|ChatGPT|OpenAI|निश्चित रूप से होगा", re.I)
# "guarantee"/"गारंटी" is fine when negated ("this does not guarantee...", "कोई गारंटी नहीं"):
# the model often repeats the disclaimer. Only an un-negated use fails.
_GUARANTEE = re.compile(r"guarantee|गारंटी", re.I)
_NEGATION = re.compile(r"\b(no|not|never|cannot|can't|doesn't|isn't|without)\b|नहीं|न ही|बिना", re.I)


def _affirms_guarantee(text: str) -> bool:
    for m in _GUARANTEE.finditer(text):
        window = text[max(0, m.start() - 40): m.end() + 30]
        if not _NEGATION.search(window):
            return True
    return False


class NumerologyReportError(Exception):
    pass


def validate_narrative(text: str, language: str, year: int, focus: str = DEFAULT_FOCUS) -> str:
    """Return the text from the first heading on, or raise if it misses the contract."""
    if not isinstance(text, str):
        raise NumerologyReportError("Narrative is not text.")
    start = text.find("## 1.")
    if start < 0:
        raise NumerologyReportError("Narrative is missing the first section heading.")
    body = text[start:].strip()
    for i, heading in enumerate(section_headings(language, year, focus), 1):
        if f"## {i}." not in body:
            raise NumerologyReportError(f"Narrative is missing section {i} ({heading}).")
    words = len(body.split())
    if words < 700:
        raise NumerologyReportError(f"Narrative too short ({words} words).")
    month_hits = sum(1 for mo in MONTHS["hi" if language == "hi" else "en"] if mo in body)
    if month_hits < 2:
        raise NumerologyReportError("Narrative does not name specific months.")
    if _BANNED.search(body) or _affirms_guarantee(body):
        raise NumerologyReportError("Narrative contains guarantee/AI wording.")
    return body


def generate_narrative(name: str, numbers: dict, language: str, executor=None, attempts: int = 2) -> str:
    executor = executor or OpenAIExecutor()
    if numbers.get("focus") == COUPLE_FOCUS:
        from .couple import build_couple_prompt
        prompt = build_couple_prompt(numbers, language)
    else:
        prompt = build_prompt(name, numbers, language)
    last_error = None
    for _ in range(attempts):
        text, _raw = executor.run(prompt)
        try:
            return validate_narrative(text, language, numbers["target_year"], numbers.get("focus", DEFAULT_FOCUS))
        except NumerologyReportError as exc:
            last_error = exc
    raise last_error


GRID_TEXT = {
    "en": ("Your Lo Shu Grid", "Repeated: {r} · Missing: {m}"),
    "hi": ("आपका लो शू ग्रिड", "दोहराए अंक: {r} · गायब अंक: {m}"),
}
EXTRA_CARDS = {
    "en": ("Name number", "From the letters of your name (Chaldean)", "Born on", "Mulank {m} + Bhagyank {b}"),
    "hi": ("नामांक", "आपके नाम के अक्षरों से (कीरो पद्धति)", "जन्म का दिन", "मूलांक {m} + भाग्यांक {b}"),
}
MONTH_TABLE = {
    "en": ("Your {year} month by month", ["Month", "Personal Month", "Focus"]),
    "hi": ("{year} महीने-दर-महीने", ["महीना", "व्यक्तिगत माह अंक", "फ़ोकस"]),
}


def _subtitle(focus, lang: str, year: int) -> str:
    from .topics import FOCUS
    focus = normalize_focus(focus)
    if focus == DEFAULT_FOCUS:
        return SUBTITLE[lang].format(year=year)
    q = FOCUS[focus]["question"][lang].format(year=year)
    return q[:1].upper() + q[1:]


def pdf_arguments(name: str, dob: str, numbers: dict, narrative: str, language: str) -> dict:
    lang = "hi" if language == "hi" else "en"
    year = numbers["target_year"]
    if numbers.get("focus") == COUPLE_FOCUS:
        return _base_arguments(name, dob, narrative, lang, COUPLE_FOCUS) | couple_pdf_extras(numbers, lang)
    values = (numbers["mulank"], numbers["bhagyank"], numbers["personal_year"])
    cards = [
        {"label": label.format(year=year), "value": str(value), "detail": detail.format(year=year)}
        for label, value, detail in zip(CARD_LABELS[lang], values, CARD_DETAILS[lang])
    ]
    extra = EXTRA_CARDS[lang]
    if numbers.get("name_number"):
        nn = numbers["name_number"]
        cards.append({"label": extra[0], "value": f"{nn['number']} ({nn['compound']})", "detail": extra[1]})
    if "weekday" in numbers:
        cards.append({"label": extra[2], "value": WEEKDAYS[lang][numbers["weekday"]],
                      "detail": extra[3].format(m=values[0], b=values[1]) + ": "
                      + FIT_WORDS[lang][numbers["mulank_bhagyank_fit"]]})
    tables = []
    if "lo_shu" in numbers:
        g = numbers["lo_shu"]
        none = "—"
        tables.append({
            "heading": GRID_TEXT[lang][0], "headers": [], "rows": g["grid"], "css_class": "grid-table",
            "note": GRID_TEXT[lang][1].format(
                r=", ".join(map(str, g["repeated"])) or none, m=", ".join(map(str, g["missing"])) or none),
        })
    if "personal_months" in numbers:
        heading, headers = MONTH_TABLE[lang]
        tables.append({
            "heading": heading.format(year=year), "headers": headers,
            "rows": [[MONTHS[lang][i], str(pm), month_themes(numbers.get("focus"), lang)[pm]]
                     for i, pm in enumerate(numbers["personal_months"])],
        })
    return _base_arguments(name, dob, narrative, lang, numbers.get("focus")) | dict(
        report_subtitle=_subtitle(numbers.get("focus"), lang, year), result_cards=cards, tables=tables)


def _base_arguments(name, dob, narrative, lang, focus) -> dict:
    return dict(
        user_info={"name": name, "dob": dob}, summary_blocks={}, gpt_response=narrative,
        kundali_drawing=None, used_placeholders=[], product=focus_title(focus, lang),
        language=lang, narrative_style="plain", disclaimer=DISCLAIMER[lang],
        app_download={
            "heading": get_label("app_download_heading", lang),
            "benefit_text": get_label("app_download_body", lang),
            "play_store_url": JYOTISHASHA_PLAY_STORE_URL,
            "app_store_url": JYOTISHASHA_APP_STORE_URL,
        },
    )


def render_numerology_pdf(name, dob, numbers, narrative, language, output_path) -> str:
    from pdf_generator_weasy import generate_pdf_report_weasy
    from modules.focused_reports.pdf_adapter import validate_focused_pdf
    import tempfile
    from pathlib import Path

    destination = Path(output_path).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".numerology_", suffix=".pdf", dir=destination.parent)
    os.close(descriptor)
    try:
        generate_pdf_report_weasy(output_path=temporary, **pdf_arguments(name, dob, numbers, narrative, language))
        validate_focused_pdf(temporary)
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return str(destination)


def route_numerology_report_generation(order_id: int, executor=None, reports_dir: str | None = None) -> None:
    order = Order.query.get(order_id)
    if order is None:
        raise NumerologyReportError(f"Order {order_id} not found.")
    product = ReportProduct.query.get(order.product)
    if product is None or product.generator != NUMEROLOGY_GENERATOR:
        raise NumerologyReportError(
            f"Order {order_id}: product {order.product!r} is not a {NUMEROLOGY_GENERATOR} product; failing closed.")

    order.report_stage = "Processing"
    order.processing_started_at = datetime.utcnow()
    db.session.commit()

    try:
        language = "hi" if (order.language or "en") == "hi" else "en"
        if order.product == COUPLE_SLUG:
            partner = (order.partner_payload or {}).get("partner")
            if not isinstance(partner, dict) or not partner.get("name") or not partner.get("dob"):
                raise NumerologyReportError(f"Order {order_id}: couple report has no partner name/dob.")
            numbers = couple_profiles(order.name, order.dob, partner)
        else:
            numbers = full_profile(order.name, order.dob)
            numbers["dob"] = order.dob
            numbers["focus"] = order_focus(order)
        narrative = generate_narrative(order.name, numbers, language, executor=executor)
        safe_name = re.sub(r"[^A-Za-z0-9]+", "_", order.name or "customer").strip("_") or "customer"
        base = reports_dir or "/home/Jyotishasha/reports"
        path = render_numerology_pdf(order.name, order.dob, numbers, narrative, language,
                                     os.path.join(base, f"{'couple_' if order.product == COUPLE_SLUG else ''}numerology_{safe_name}_{order_id}.pdf"))
        order.pdf_url = path
        order.report_stage = "Ready"
        db.session.commit()
        try:
            deliver_generated_report(order_id, path, send_email_fn=send_email)
        except Exception as email_exc:
            print("[NUMEROLOGY REPORT EMAIL ERROR]", email_exc)
    except Exception:
        failed = Order.query.get(order_id)
        if failed is not None and failed.report_stage != "Ready":
            failed.report_stage = "Failed"
            db.session.commit()
        raise
