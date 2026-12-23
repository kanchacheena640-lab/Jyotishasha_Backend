"""Order -> PDF -> email for the dasha phase report. No AI call."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta

from email_utils import send_email
from extensions import db
from models import Order
from modules.dasha_phase.evidence import PRODUCT_SLUG, DashaPhaseError, build_dasha_phase_evidence
from modules.dasha_phase.pdf import render_dasha_phase_pdf
from modules.payments.report_delivery_service import deliver_generated_report

REPORTS_DIR = "/home/Jyotishasha/reports"


def order_day(order) -> date:
    """The order's date in India, so that a retry weeks later still reports the phase that was bought."""
    created = getattr(order, "created_at", None) or datetime.utcnow()
    return (created.replace(tzinfo=None) + timedelta(hours=5, minutes=30)).date()


def route_dasha_phase_report_generation(order_id: int, reports_dir: str | None = None) -> str:
    from full_kundali_api import calculate_full_kundali

    order = Order.query.get(order_id)
    if order is None:
        raise DashaPhaseError(f"Order {order_id} not found.")
    if order.product != PRODUCT_SLUG:
        raise DashaPhaseError(f"Order {order_id}: product {order.product!r} is not {PRODUCT_SLUG}.")

    order.report_stage = "Processing"
    order.processing_started_at = datetime.utcnow()
    db.session.commit()
    try:
        language = "hi" if (order.language or "en") == "hi" else "en"
        lat, lon = float(order.latitude), float(order.longitude)
        kundali = calculate_full_kundali(name=order.name, dob=order.dob, tob=order.tob, lat=lat, lon=lon, language="en")
        ev = build_dasha_phase_evidence(kundali, lat, lon, order_day(order))
        person = {"name": order.name, "dob": order.dob, "tob": order.tob, "pob": order.pob or ""}
        base = reports_dir or REPORTS_DIR
        os.makedirs(base, exist_ok=True)
        path = render_dasha_phase_pdf(ev, person, language, os.path.join(base, f"{PRODUCT_SLUG}_{order_id}.pdf"))
        order.pdf_url = path
        order.report_stage = "Ready"
        db.session.commit()
        try:
            deliver_generated_report(order_id, path, send_email_fn=send_email)
        except Exception as email_exc:  # the report is Ready; the service records the delivery failure
            print("[DASHA PHASE REPORT EMAIL ERROR]", email_exc)
        return path
    except Exception:
        failed = Order.query.get(order_id)
        if failed is not None and failed.report_stage != "Ready":
            failed.report_stage = "Failed"
            db.session.commit()
        raise
