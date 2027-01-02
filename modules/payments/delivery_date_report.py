"""Order -> PDF -> email for the Rs199 Best Baby Delivery Date & Time report.

The order holds the MOTHER's name, birth date, time and place. Generation is deterministic
(delivery_date_evidence + delivery_date_pdf), so there is no AI call and no prompt.
"""
from __future__ import annotations

import os
from datetime import datetime

from email_utils import send_email
from extensions import db
from models import Order
from modules.payments.delivery_date_evidence import PRODUCT_SLUG, build_delivery_date_evidence
from modules.payments.delivery_date_pdf import render_delivery_date_pdf
from modules.payments.report_delivery_service import deliver_generated_report

REPORTS_DIR = "/home/Jyotishasha/reports"


class DeliveryDateReportError(Exception):
    pass


def route_delivery_date_report_generation(order_id: int, reports_dir: str | None = None) -> str:
    order = Order.query.get(order_id)
    if order is None:
        raise DeliveryDateReportError(f"Order {order_id} not found.")
    if order.product != PRODUCT_SLUG:
        raise DeliveryDateReportError(f"Order {order_id}: product {order.product!r} is not {PRODUCT_SLUG}.")

    order.report_stage = "Processing"
    order.processing_started_at = datetime.utcnow()
    db.session.commit()
    try:
        language = "hi" if (order.language or "en") == "hi" else "en"
        lat, lon = float(order.latitude), float(order.longitude)
        ev = build_delivery_date_evidence(order.dob, order.tob, lat, lon,
                                          month=(order.partner_payload or {}).get("delivery_month"))
        mother = {"name": order.name, "dob": order.dob, "tob": order.tob, "pob": order.pob or ""}
        base = reports_dir or REPORTS_DIR
        os.makedirs(base, exist_ok=True)
        path = render_delivery_date_pdf(ev, mother, language, os.path.join(base, f"{PRODUCT_SLUG}_{order_id}.pdf"))
        order.pdf_url = path
        order.report_stage = "Ready"
        db.session.commit()
        try:
            deliver_generated_report(order_id, path, send_email_fn=send_email)
        except Exception as email_exc:  # report is Ready; a delivery failure is recorded by the service
            print("[DELIVERY DATE REPORT EMAIL ERROR]", email_exc)
        return path
    except Exception:
        failed = Order.query.get(order_id)
        if failed is not None and failed.report_stage != "Ready":
            failed.report_stage = "Failed"
            db.session.commit()
        raise
